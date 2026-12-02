"""Run the frozen matrix study on Power BI Desktop or replay all observations offline."""
import argparse
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from daxlab import input_hash, run_engine
from ledger import read_file
from matrix import AXES, MODELS, archived_candidate
from matrix_queries import build_request
from matrix_score import evaluate
from pilot import new_directory, write_json


FORMAT = "dax-matrix-study-evidence/1"
LEDGERS = ("weights", "zero-cost", "cross-store", "sparse")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def plans(protocol, directory):
    require(protocol["format"] == "dax-matrix-frozen/1" and protocol["axes"] == list(AXES)
            and protocol["views"] == ["scalar", "matrix"], "The study protocol or query layout differs from the frozen design.")
    require([item["id"] for item in protocol["ledgers"]] == list(LEDGERS)
            and set(protocol["models"]) == set(MODELS), "The frozen ledger or model list is incomplete.")
    candidates = {}
    for model, spec in protocol["models"].items():
        candidate = archived_candidate(model)
        identity = {key: candidate[key] for key in ("source", "raw_sha256", "expression_sha256")}
        require(identity == spec, f"The archived {model} response does not match its frozen hash.")
        candidates[model] = candidate
    for item in protocol["ledgers"]:
        ledger = item["id"]
        require(item["input"] == f"inputs/{ledger}.json", f"Unexpected input filename for {ledger}.")
        envelope = read_file(directory / item["input"])
        revision = envelope["history"][-1]
        sales = revision["draft"]["tables"]["Sales"]
        require(input_hash(envelope) == item["input_sha256"] and revision["digest"] == item["lock_sha256"]
                and input_hash(sales) == item["sales_sha256"], f"Ledger {ledger} differs from the frozen input.")
        for model, candidate in candidates.items():
            request = build_request(envelope, candidate["expression"], list(AXES))
            identity = {"ledger": ledger, "model": model, **protocol["models"][model],
                        "input_sha256": item["input_sha256"], "lock_sha256": item["lock_sha256"],
                        "request_sha256": input_hash(request)}
            yield identity, request, item["domain"]


def score(protocol, identity, request, domain, native):
    review = evaluate(request, native)
    require(review["version"] == protocol["engine_version"],
            f"实测引擎 {review['version']} 与冻结版本 {protocol['engine_version']} 不同。")
    require(review["domain"] == domain, "计分域与预先冻结的交易、门店及坐标数不符。")
    review.update(source=identity["source"], expression_sha256=identity["expression_sha256"])
    return review


def observation(protocol, identity, request, domain, native):
    # Invalid or wrong-version observations stay in the archive for inspection.
    entry = {**identity, "native_sha256": input_hash(native)}
    try:
        review = score(protocol, identity, request, domain, native)
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        return {**entry, "status": "invalid_observation", "error": str(exc)}, None
    return {**entry, "status": "observed", "error": None}, review


def error_message(exc):
    if isinstance(exc, subprocess.CalledProcessError):
        return f"The Power BI engine exited with code {exc.returncode}."
    if isinstance(exc, OSError):
        return f"{type(exc).__name__}: {exc.strerror or str(exc)}"
    return str(exc)


def live(protocol, identity, request, domain):
    try:
        native = run_engine(request)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return {**identity, "native_sha256": None, "status": "engine_failure",
                "error": error_message(exc)}, None, None
    entry, review = observation(protocol, identity, request, domain, native)
    return entry, review, native


def load_manifest(source, protocol, scheduled):
    manifest = read_file(source / "manifest.json")
    require(manifest["format"] == FORMAT and manifest["protocol_sha256"] == input_hash(protocol),
            "The native archive does not match the frozen protocol hash.")
    entries = manifest["runs"]
    require(isinstance(entries, dict) and set(entries) == set(scheduled),
            "Run IDs in the archive differ from the frozen schedule.")
    files = {"manifest.json"}
    files.update(f"{name}.json" for name, item in entries.items() if item["native_sha256"] is not None)
    require({p.name for p in source.iterdir()} == files, "The archive contains missing or unexpected native files.")
    return entries


def reread(protocol, identity, request, domain, entry, path):
    if entry["native_sha256"] is None:
        reason = entry["error"]
        expected = {**identity, "native_sha256": None, "status": "engine_failure", "error": reason}
        require(entry == expected and isinstance(reason, str) and reason.strip(),
                f"Incomplete engine failure record for {path.stem}.")
        return expected, None, None
    native = read_file(path)
    expected, review = observation(protocol, identity, request, domain, native)
    require(entry == expected, f"The inputs, native hash or score status for {path.stem} differ from the manifest.")
    return expected, review, native


def execute(directory, output, evidence=None):
    from analysis import render_markdown, summarize

    protocol = read_file(directory / "protocol.json")
    scheduled = {f"{identity['ledger']}-{identity['model']}": (identity, request, domain)
                 for identity, request, domain in plans(protocol, directory)}
    archived = load_manifest(evidence, protocol, scheduled) if evidence is not None else None
    with new_directory(output) as stage:
        raw = stage / "evidence"
        raw.mkdir()
        reviews = stage / "evaluations"
        reviews.mkdir()
        records, entries = {}, {}
        for name, (identity, request, domain) in scheduled.items():
            if archived is None:
                entry, review, native = live(protocol, identity, request, domain)
            else:
                entry, review, native = reread(protocol, identity, request, domain, archived[name],
                                             evidence / f"{name}.json")
            entries[name] = entry
            records[identity["ledger"], identity["model"]] = review
            if entry["native_sha256"] is not None:
                write_json(raw / f"{name}.json", native)
            write_json(reviews / f"{name}.json", review)
            print(f"{name}: {entry['status']}" + (f" — {entry['error']}" if entry["error"] else ""), flush=True)
        write_json(raw / "manifest.json",
                   {"format": FORMAT, "protocol_sha256": input_hash(protocol), "runs": entries})
        summary = summarize(protocol, records)
        write_json(stage / "summary.json", summary)
        (stage / "REPORT.md").write_text(render_markdown(summary), encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    run = sub.add_parser("run", help="Run both archived measures against the frozen ledgers in Power BI Desktop.")
    replay = sub.add_parser("replay", help="Rebuild cell scores and paired counts from the archived Tabular responses.")
    replay.add_argument("--evidence", type=Path, default=HERE / "evidence")
    for command in (run, replay):
        command.add_argument("--out", type=Path, required=True, help="Write results to a new directory.")
    args = parser.parse_args()
    execute(HERE, args.out, getattr(args, "evidence", None))


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (ValueError, KeyError, OSError, TypeError, IndexError) as exc:
        sys.exit(f"Matrix study failed: {exc}")
