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

from daxlab import input_hash
from ledger import json_text, new_json, read_file
from ledger_model import validate_lock
from pilot_intake import HEADER, load_intake
import pilot_report
from pilot_score import COHORT, COHORT_SHA256, aggregate, evaluate, frozen_cohort


ROOT = Path(__file__).resolve().parent
STUDY = COHORT.parent
FORMAT = "dax-ledger-pilot/1"
GROUPS = ("main", "supplement", "internal")


@contextmanager
def new_directory(destination):
    if destination.exists():
        raise ValueError(f"输出目录已存在，请指定新目录：{destination}")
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
            raise ValueError(f"同名账本内容不同，请核对原文件：{path}")
    return digest


def receive(file, workspace, version=None):
    directory = workspace / "locks"
    if not (workspace / "INTAKE.csv").is_file() or not directory.is_dir():
        raise ValueError("请先用 init 建立含 INTAKE.csv 和 locks 的收件目录。")
    envelope = read_file(file)
    draft = validate_lock(envelope)
    history = envelope["history"]
    ids = [entry["digest"] for entry in history]
    pinned = ids[-1] if version is None else version
    if pinned not in ids:
        raise ValueError("指定的版本摘要不在这份账本的修订链中。")
    store_lock(directory, envelope)
    if pinned != ids[-1]:
        store_lock(directory, {**envelope, "history": history[:ids.index(pinned) + 1]})
    print(f"题号 {draft['task']}\n首次提交根摘要 {ids[0]}\n所选锁定版本摘要 {pinned}\n最新版本摘要 {ids[-1]}")


def collect(workspace, inputs):
    csv_file = inputs / "INTAKE.csv"
    if not (workspace / "locks").is_dir():
        raise ValueError("收件目录缺少 locks 子目录。")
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
            raise ValueError("工程样例的锁定摘要与冻结预演不一致。")
        store_lock(inputs / "locks", envelope)
        locks[tid] = envelope
    return {"rows": []}, {("项目随附示例", "internal"): locks}


def verify_calibration(result, baseline):
    """Check each observation, including excluded cells. Engine messages may be localized."""
    if result["input_sha256"] != input_hash(baseline["request"]):
        raise ValueError("内部校准请求与冻结预演不一致。")
    known = {(r["task"], r["scope"], r["sample"]): r for r in baseline["paired_cells"]}
    for ledger in result["ledgers"]:
        for cell in ledger["cells"]:
            for sample, arms in cell["candidates"].items():
                key = (ledger["task"], cell["id"], sample)
                row = known.pop(key)
                if (cell["state"] != row["state"] or cell["expect"] != row["expected"]
                        or cell["python"] != row["python"] or cell["gold"] != row["gold"]):
                    raise ValueError(f"内部校准参考值或资格发生变化：{key}")
                for arm, observation in arms.items():
                    expected = row["values"][arm]
                    if (observation["score"] != row["statuses"][arm]
                            or observation["state"] != expected["state"]
                            or observation.get("value") != expected.get("value")):
                        raise ValueError(f"内部校准观察与冻结预演不一致：{key} {arm}")
    if known:
        raise ValueError("内部校准缺少预演观察。")


def read_manifest(archive):
    manifest = read_file(archive / "manifest.json")
    if (not isinstance(manifest, dict) or manifest.get("format") != FORMAT
            or manifest.get("mode") not in ("pilot", "calibration")
            or not isinstance(manifest.get("records"), dict)):
        raise ValueError("无法识别该复核归档清单。")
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
            raise ValueError("归档输入与清单摘要不一致。")
        if {p.name for p in (prior / "inputs" / "locks").glob("*.json")} != set(manifest["locks"]):
            raise ValueError("归档的锁定文件清单不完整或有额外文件。")
    row_index = {(r["participant"], r["task"]): r for r in intake["rows"] if r["group"] in GROUPS}
    authors = []
    for (person, group), locks in grouped.items():
        key = input_hash({tid: env["history"][-1]["digest"] for tid, env in locks.items()}) + ".json"
        recording = None
        if expected is not None:
            recording = read_file(prior / "records" / key)
            if not isinstance(recording, dict) or input_hash(recording) != expected["records"].get(key):
                raise ValueError("原生记录与归档清单摘要不一致。")
        elif baseline is not None and not live:
            recording = baseline["native"]
            if not isinstance(recording, dict):
                raise ValueError("工程预演缺少原生记录。")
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
        raise ValueError("归档清单与已复核的原生记录不一致。")
    totals = {g: aggregate([ledger for a in authors if a["group"] == g for ledger in a["ledgers"]])
              for g in GROUPS}
    data = {"mode": mode, "intake": intake, "authors": authors, "groups": totals}
    write_json(stage / "manifest.json", manifest)
    write_json(stage / "evaluation.json", data)
    (stage / "report.html").write_text(pilot_report.render(data), encoding="utf-8", newline="\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description="独立账本试点的收件、配对评分和离线回放")
    subs = parser.add_subparsers(dest="command", required=True)
    init = subs.add_parser("init", help="创建只有空登记表和锁定目录的工作区")
    accept = subs.add_parser("receive", help="校验导入账本并打印登记用摘要")
    accept.add_argument("file", type=Path)
    accept.add_argument("--workspace", type=Path, required=True)
    accept.add_argument("--version", help="需冻结的修订摘要，默认取提交文件最后一版")
    run = subs.add_parser("run", help="按实际收件登记评分，非空时需要原生引擎")
    run.add_argument("workspace", type=Path)
    calibration = subs.add_parser("calibrate", help="用两份工程账本逐格核对冻结结果")
    calibration.add_argument("--live", action="store_true", help="在本机原生引擎重新执行工程校准")
    replay = subs.add_parser("replay", help="用归档收件和引擎记录离线重算")
    replay.add_argument("archive", type=Path)
    for cmd in (init, run, calibration, replay):
        cmd.add_argument("--out", type=Path, required=True, help="新的输出目录")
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
        print(f"试点复核失败：{error}", file=sys.stderr)
        sys.exit(2)
