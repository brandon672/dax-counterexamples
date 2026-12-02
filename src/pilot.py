"""Receive, score and replay the independent-ledger pilot."""
import argparse
from collections import defaultdict
from contextlib import contextmanager
import csv
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from lab_paths import ROOT
from daxlab import input_hash
from ledger import json_text, new_json, read_file
from ledger_model import validate_lock
from pilot_intake import HEADER, load_intake
import pilot_report
from pilot_score import COHORT, COHORT_SHA256, aggregate, evaluate, frozen_cohort


STUDY = COHORT.parent
FORMAT = "dax-ledger-pilot/1"
GROUPS = ("main", "supplement", "internal")


@contextmanager
def new_directory(destination):
    if destination.exists():
        raise ValueError(f"Choose a new output directory. This one already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Build in a sibling so a failed run never exposes a partial result.
    with tempfile.TemporaryDirectory(dir=destination.parent) as working:
        stage = Path(working) / "ready"
        stage.mkdir()
        yield stage
        if destination.exists():
            raise FileExistsError(destination)
        stage.rename(destination)


def write_json(path, value):
    path.write_text(json_text(value), encoding="utf-8", newline="\n")


def initialize(destination):
    with new_directory(destination) as stage:
        with (stage / "INTAKE.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            csv.writer(stream).writerow(HEADER)
        (stage / "locks").mkdir()


def store_lock(directory, envelope):
    digest = envelope["history"][-1]["digest"]
    path = directory / f"{digest}.json"
    try:
        new_json(path, envelope)
    except FileExistsError:
        if read_file(path) != envelope:
            raise ValueError(f"A different ledger is already stored at {path}. Check the original submission.")
    return digest


def receive(file, workspace, version=None):
    directory = workspace / "locks"
    if not (workspace / "INTAKE.csv").is_file() or not directory.is_dir():
        raise ValueError("Run the pilot init command first to create INTAKE.csv and the locks directory.")
    envelope = read_file(file)
    draft = validate_lock(envelope)
    history = envelope["history"]
    ids = [entry["digest"] for entry in history]
    pinned = ids[-1] if version is None else version
    if pinned not in ids:
        raise ValueError("The requested revision digest is absent from this ledger's history.")
    store_lock(directory, envelope)
    if pinned != ids[-1]:
        store_lock(directory, {**envelope, "history": history[:ids.index(pinned) + 1]})
    print(f"Task {draft['task']}\nFirst submission digest: {ids[0]}\nSelected revision digest: {pinned}\nLatest revision digest: {ids[-1]}")


def collect(workspace, inputs):
    csv_file = inputs / "INTAKE.csv"
    if not (workspace / "locks").is_dir():
        raise ValueError("The intake workspace needs a locks directory.")
    shutil.copyfile(workspace / "INTAKE.csv", csv_file)
    intake, authors = load_intake(csv_file, workspace / "locks", snapshot_dir=inputs / "locks")
    grouped = defaultdict(dict)
    for row in intake["rows"]:
        if row["group"] in GROUPS:
            person, task = row["participant"], row["task"]
            grouped[person, row["group"]][task] = authors[person][task]
    return intake, grouped


def calibration_inputs(inputs, prior, baseline):
    locks = {}
    for tid, name in (("05", "receipts"), ("07", "margin")):
        digest = baseline["request"]["ledger_lock_sha256_by_task"][tid]
        path = (prior / "inputs" / "locks" / f"{digest}.json" if prior else
                ROOT / "examples" / "ledgers" / name / "lock.json")
        envelope = read_file(path)
        validate_lock(envelope)
        if envelope["history"][-1]["digest"] != digest:
            raise ValueError("The example ledger digest differs from the frozen calibration.")
        store_lock(inputs / "locks", envelope)
        locks[tid] = envelope
    return {"rows": []}, {("项目随附示例", "internal"): locks}


def verify_calibration(result, baseline):
    """Check each observation, including excluded cells. Engine messages may be localized."""
    if result["input_sha256"] != input_hash(baseline["request"]):
        raise ValueError("The calibration request differs from the frozen run.")
    known = {(r["task"], r["scope"], r["sample"]): r for r in baseline["paired_cells"]}
    for ledger in result["ledgers"]:
        for cell in ledger["cells"]:
            for sample, arms in cell["candidates"].items():
                key = (ledger["task"], cell["id"], sample)
                row = known.pop(key)
                if (cell["state"] != row["state"] or cell["expect"] != row["expected"]
                        or cell["python"] != row["python"] or cell["gold"] != row["gold"]):
                    raise ValueError(f"The reference value or scoring eligibility changed at {key}.")
                for arm, observation in arms.items():
                    expected = row["values"][arm]
                    if (observation["score"] != row["statuses"][arm]
                            or observation["state"] != expected["state"]
                            or observation.get("value") != expected.get("value")):
                        raise ValueError(f"The calibration result at {key} in {arm} differs from the frozen run.")
    if known:
        raise ValueError("The calibration is missing observations from the frozen run.")


def read_manifest(archive):
    manifest = read_file(archive / "manifest.json")
    if (not isinstance(manifest, dict) or manifest.get("format") != FORMAT
            or manifest.get("mode") not in ("pilot", "calibration")
            or not isinstance(manifest.get("records"), dict)):
        raise ValueError("Unrecognized pilot archive manifest.")
    return manifest


def build(stage, mode, workspace=None, prior=None, expected=None, live=False):
    inputs = stage / "inputs"
    lock_dir = inputs / "locks"
    lock_dir.mkdir(parents=True)
    records = stage / "records"
    records.mkdir()
    manifest = {"format": FORMAT, "mode": mode, "cohort_sha256": COHORT_SHA256, "records": {}}
    frozen_cohort()  # Even an empty intake references a specific verified cohort.
    baseline = None
    if mode == "calibration":
        baseline = read_file(STUDY / "internal-check.json")
        intake, grouped = calibration_inputs(inputs, prior, baseline)
    else:
        intake, grouped = collect(workspace, inputs)
        manifest["intake_sha256"] = sha256((inputs / "INTAKE.csv").read_bytes()).hexdigest()
    manifest["locks"] = {p.name: input_hash(read_file(p)) for p in sorted(lock_dir.glob("*.json"))}
    if expected is not None:
        if any(expected.get(k) != v for k, v in manifest.items() if k != "records"):
            raise ValueError("The archived inputs differ from the manifest digests.")
        if {p.name for p in (prior / "inputs" / "locks").glob("*.json")} != set(manifest["locks"]):
            raise ValueError("The archived lock files do not match the manifest inventory.")
    row_index = {(r["participant"], r["task"]): r for r in intake["rows"] if r["group"] in GROUPS}
    authors = []
    for (person, group), locks in grouped.items():
        key = input_hash({tid: env["history"][-1]["digest"] for tid, env in locks.items()}) + ".json"
        recording = None
        if expected is not None:
            recording = read_file(prior / "records" / key)
            if not isinstance(recording, dict) or input_hash(recording) != expected["records"].get(key):
                raise ValueError("The native record differs from the digest in the archive manifest.")
        elif baseline is not None and not live:
            recording = baseline["native"]
            if not isinstance(recording, dict):
                raise ValueError("The calibration archive is missing its native engine record.")
        result, native = evaluate(locks, recording)
        if baseline is not None:
            verify_calibration(result, baseline)
        else:
            for ledger in result["ledgers"]:
                row = row_index[person, ledger["task"]]
                if row["later_digests"]:
                    ledger["followups"] = pilot_report.read_followups(row, lock_dir)
        write_json(records / key, native)
        manifest["records"][key] = input_hash(native)
        authors.append({"participant": person, "group": group, **result})
    if expected is not None and (manifest != expected or not (prior / "records").is_dir()
            or {p.name for p in (prior / "records").glob("*.json")} != set(manifest["records"])):
        raise ValueError("The archive manifest differs from the verified native records.")
    totals = {g: aggregate([ledger for a in authors if a["group"] == g for ledger in a["ledgers"]])
              for g in GROUPS}
    data = {"mode": mode, "intake": intake, "authors": authors, "groups": totals}
    write_json(stage / "manifest.json", manifest)
    write_json(stage / "evaluation.json", data)
    (stage / "report.html").write_text(pilot_report.render(data), encoding="utf-8", newline="\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Collect independent ledgers, score paired submissions and replay a pilot archive.")
    subs = parser.add_subparsers(dest="command", required=True)
    init = subs.add_parser("init", help="Create an empty intake register and a directory for locked ledgers")
    accept = subs.add_parser("receive", help="Validate a submitted ledger and print its revision digests")
    accept.add_argument("file", type=Path)
    accept.add_argument("--workspace", type=Path, required=True)
    accept.add_argument("--version", help="Revision digest to lock (default: the most recent submitted revision)")
    run = subs.add_parser("run", help="Score the intake register (requires the native engine for populated submissions)")
    run.add_argument("workspace", type=Path)
    calibration = subs.add_parser("calibrate", help="Check the two example ledgers against the frozen calibration")
    calibration.add_argument("--live", action="store_true", help="Run the calibration on a local native engine")
    replay = subs.add_parser("replay", help="Rebuild the pilot report offline from the archived register and engine records")
    replay.add_argument("archive", type=Path)
    for cmd in (init, run, calibration, replay):
        cmd.add_argument("--out", type=Path, required=True, help="New output directory")
    args = parser.parse_args(argv)
    if args.command == "receive":
        receive(args.file, args.workspace, args.version)
        return
    if args.command == "init":
        initialize(args.out)
    else:
        with new_directory(args.out) as stage:
            if args.command == "replay":
                expected = read_manifest(args.archive)
                build(stage, expected["mode"], args.archive / "inputs", args.archive, expected)
            elif args.command == "run":
                build(stage, "pilot", workspace=args.workspace)
            else:
                build(stage, "calibration", live=args.live)
    print(args.out.resolve())


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (KeyError, ValueError, OSError, subprocess.SubprocessError, RecursionError) as error:
        print(f"Pilot review failed: {error}", file=sys.stderr)
        sys.exit(2)
