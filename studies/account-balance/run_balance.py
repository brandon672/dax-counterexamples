"""Record or replay the frozen account-balance experiment against three independent calculations."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
sys.path.append(str(HERE.parent / "rollup-transfer"))

from daxlab import input_hash, read_json
from generate_balance import jobs, read_generations
from independent import verify
from lab_paths import fresh_name
from native_balance import build_request, score
from paired_balance import markdown, summarize
from pilot import new_directory, write_json
from run_study import capture


def frozen():
    config = read_json(HERE / "protocol.json")
    ledgers = read_json(HERE / "inputs.json")
    anchors = read_json(HERE / "anchors.json")
    for label, item in (("jobs", jobs()), ("inputs", ledgers), ("anchors", anchors)):
        if input_hash(item) != config["sha256"][label]:
            raise ValueError(f"Changed frozen {label}")
    verify(ledgers, anchors)
    return config, ledgers, anchors


def matched_anchors(result, anchor):
    def amounts(rows):
        return {(r["account"], r["day"], r["level"]): r["expected"] for r in rows}

    left = [*result["cells"], result["boundary"]]
    right = [*anchor["cells"], anchor["boundary"]]
    if len(left) != len(right) or amounts(left) != amounts(right):
        raise ValueError("The native and Python references disagree with the frozen SQL-checked answers.")


def check_control(row, config):
    expected_failures = config["control_failures"][row["id"]]
    for name, observed in row["results"].items():
        failures = [cell for cell in observed["cells"] if cell["state"] != "pass"]
        wanted = expected_failures.get(name)
        if wanted is None:
            ok = not failures
        else:
            ok = (len(failures) == 1 and failures[0]["level"] == "total"
                  and failures[0]["state"] == "wrong" and failures[0]["actual"] == wanted)
        if not ok or observed["boundary"]["state"] != "pass":
            raise ValueError(f"Calibration failure: {row['id']} on {name}")


def execute(args):
    config, ledgers, anchors = frozen()
    panel = read_generations(args.generations)
    requests, assignments = {}, {}
    for item in [*panel, *config["controls"]]:
        assignments[item["id"]] = {}
        if item["expression"]:
            for name, ledger in ledgers.items():
                req = build_request(ledger, item["expression"])
                key = input_hash(req)
                requests[key] = req
                assignments[item["id"]][name] = key
    identity = {"format": "dax-account-balance-native/1", "protocol_sha256": input_hash(config),
                "generations_sha256": input_hash(read_json(args.generations)), "assignments": assignments}
    if args.command == "record":
        readings = capture(requests, args.cache, args.workers, config["engine_version"])
    else:
        archive = read_json(args.native)
        if any(archive.get(k) != v for k, v in identity.items()):
            raise ValueError("Archive and frozen inputs disagree.")
        readings = archive["observations"]
        if set(readings) != set(requests) or input_hash(readings) != archive["observations_sha256"]:
            raise ValueError("Missing or altered native responses.")

    models, controls, checked = [], {}, {}
    for item in [*panel, *config["controls"]]:
        observations = {}
        for name, key in assignments[item["id"]].items():
            if key not in checked:
                if readings[key]["result"]["version"] != config["engine_version"]:
                    raise ValueError("Unscheduled Tabular version.")
                checked[key] = score(ledgers[name], item["expression"], readings[key])
                matched_anchors(checked[key], anchors[name])
            observations[name] = checked[key]
        if "model" in item:
            models.append({"id": item["id"], "model": item["model"], "variant": item["id"].split("-")[1],
                           "expression": item["expression"], "results": observations})
        else:
            check_control({**item, "results": observations}, config)
            controls[item["id"]] = observations

    summary = summarize(models, config["screen_mixed_detail"])
    with new_directory(args.out) as stage:
        write_json(stage / "summary.json", summary)
        write_json(stage / "controls.json", controls)
        (stage / "REPORT.md").write_text(markdown(summary).rstrip() + "\n", encoding="utf-8", newline="\n")
        if args.command == "record":
            write_json(stage / "native.json", {**identity, "observations_sha256": input_hash(readings),
                                               "observations": readings})
    print(f"Verified {len(models)} responses, {len(controls)} controls and {len(checked)} distinct native requests.")
    print(f"Report: {(args.out / 'REPORT.md').resolve()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    record = sub.add_parser("record", help="Capture original Power BI Tabular matrices and missing-account probes.")
    record.add_argument("--cache", type=Path, default=ROOT / "runs/balance-cache")
    record.add_argument("--workers", type=int, choices=(1, 2), default=1)
    record.add_argument("--out", type=Path, required=True)
    replay = sub.add_parser("replay", help="Rebuild all scores from the archived model and Tabular responses.")
    replay.add_argument("--native", type=Path, default=HERE / "evidence/native.json")
    replay.add_argument("--out", type=Path, help="New output directory (default: a timestamped folder under runs/)")
    for cmd in (record, replay):
        cmd.add_argument("--generations", type=Path, default=HERE / "evidence/generations.json")
    args = parser.parse_args()
    if args.out is None:
        args.out = fresh_name("balance")
    execute(args)


if __name__ == "__main__":
    main()
