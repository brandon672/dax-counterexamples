"""Capture or replay the two matrix reads skipped by the Case A structural check."""
import argparse
import json
from pathlib import Path
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from daxlab import input_hash
from minimize_cases import load_cases
from minimize_native import NativeSession

ARCHIVE = HERE / "single-store.json"


def original_deletions(case):
    with ZipFile(HERE / "evidence.zip") as archive:
        arm = json.loads(archive.read("A-ddmin.json"))
    trace = arm["trace"]
    evaluations = {e["id"]: e for e in trace["evaluations"]}
    deletions = {}
    for removal in trace["certificate"]:
        ids = removal["remaining"]
        rejection = case.precheck(ids)
        if rejection is None:
            continue
        archived = evaluations[removal["evaluation"]]
        if (ids != [i for i in trace["minimal"] if i != removal["removed"]]
                or archived["remaining"] != ids or archived["verdict"] != rejection
                or input_hash(case.request(ids)) in arm["native"]):
            raise ValueError("The subset does not match a structurally pruned Case A deletion.")
        deletions[removal["removed"]] = ids
    if set(deletions) != {3, 10}:
        raise ValueError("Expected the original two single-store deletions.")
    return deletions


def replay(payload):
    case = load_cases()["A"]
    deletions = original_deletions(case)
    records = payload["records"]
    if (payload["records_sha256"] != input_hash(records)
            or [r["removed"] for r in records] != list(deletions)):
        raise ValueError("Supplemental recordings are incomplete or have changed.")
    results = {}
    for record in records:
        line = record["removed"]
        ids = deletions[line]
        if record["request"] != case.request(ids):
            raise ValueError(f"The native input for deletion {line} differs from the frozen request.")
        observed = case.observations(ids, record["receipt"])
        if ("total" not in observed or observed["entity_count"] != 1 or
                any(c["state"] == "error" for c in observed["cells"])):
            raise ValueError(f"No complete single-store result for deletion {line}.")
        results[line] = observed
    return results


def capture():
    case = load_cases()["A"]
    deletions = original_deletions(case)
    with NativeSession() as engine:
        records = []
        for line, ids in deletions.items():
            request = case.request(ids)
            records.append({"removed": line, "request": request, "receipt": engine.evaluate(request)})
    return {"records_sha256": input_hash(records), "records": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("replay").add_argument("--archive", type=Path, default=ARCHIVE)
    commands.add_parser("capture").add_argument("--out", type=Path,
                                                default=ROOT / "runs/minimize/A/single-store.json")
    args = parser.parse_args()
    payload = capture() if args.command == "capture" else json.loads(args.archive.read_text("utf-8"))
    observed = replay(payload)
    if args.command == "capture":
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for line, result in observed.items():
        total = result["total"]
        print(f"Remove {line}: {result['represented_entities'][0]} only, "
              f"grand total reference {total['expected']}, model {total['actual']}.")


if __name__ == "__main__":
    main()
