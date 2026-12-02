"""Run the paired six-cell screening experiment or replay the archived native queries."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from analysis import analyze, markdown
from daxlab import input_hash, read_json, run_engine
from generate import jobs, read_generations
from inference import persist
from native_matrix import build_request, score
from pilot import new_directory, write_json


def frozen_inputs():
    protocol = read_json(HERE / "protocol.json")
    if input_hash(jobs()) != protocol["model_jobs_sha256"]:
        raise ValueError("Prompt roster differs from the frozen protocol.")
    ledgers = {name: [] for name in protocol["ledgers"]}
    with (HERE / "ledgers.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            name = row.pop("ledger")
            for column in ("LineID", "Revenue", "Cost"):
                row[column] = int(row[column])
            ledgers[name].append(row)
    for name, rows in ledgers.items():
        if input_hash(rows) != protocol["ledger_sha256"][name]:
            raise ValueError(f"Frozen ledger changed: {name}")
    return protocol, ledgers


def prepare(panel, controls, ledgers):
    requests, mapping = {}, {}
    for item in [*panel, *controls]:
        job_id, task, formula = item["id"], item["task"], item["expression"]
        mapping[job_id] = {}
        if not formula:
            continue
        for name, sales in ledgers.items():
            request = build_request(task, sales, formula)
            digest = input_hash(request)
            requests[digest] = request
            mapping[job_id][name] = digest
    return requests, mapping


def capture(requests, cache, workers, version):
    cache.mkdir(parents=True, exist_ok=True)
    def observe(item):
        key, req = item
        path = cache / (key + ".json")
        if path.exists():
            native = read_json(path)
        else:
            native = run_engine(req)
            if native["input_sha256"] != key or native["result"]["version"] != version:
                raise ValueError("Unexpected native engine version or input digest.")
            persist(path, native)
        return key, native

    with ThreadPoolExecutor(max_workers=workers) as pool:
        readings = {}
        for count, (key, native) in enumerate(pool.map(observe, requests.items()), 1):
            readings[key] = native
            print(f"Verified native capture {count}/{len(requests)}", flush=True)
        return readings


def evaluate_panel(protocol, ledgers, panel, mapping, natives):
    observed, controls = [], {}
    scored = {}
    for item in [*panel, *protocol["controls"]]:
        task, formula = item["task"], item["expression"]
        results = {}
        for name, key in mapping[item["id"]].items():
            if key not in scored:
                native = natives[key]
                if native["result"]["version"] != protocol["engine_version"]:
                    raise ValueError("Unexpected engine version.")
                scored[key] = score(task, ledgers[name], native, formula=formula)
            results[name] = scored[key]
        if "model" in item:
            observed.append({"id": item["id"], "model": item["model"], "task": task,
                             "variant": item["id"].split("-")[1], "expression": formula,
                             "status": "extracted" if formula else "unextractable", "ledgers": results})
        else:
            for name, cells in results.items():
                if item["expected"] == "all_pass":
                    ok = all(c["state"] == "pass" for c in cells)
                else:
                    ok = (all(c["state"] == "pass" for c in cells if c["level"] == "detail")
                          and any(c["state"] == "wrong" for c in cells if c["level"] != "detail"))
                if not ok:
                    raise ValueError(f"Measurement control failed: {item['id']} / {name}")
            controls[item["id"]] = results
    return observed, controls


def execute(args):
    protocol, ledgers = frozen_inputs()
    panel = read_generations(args.generations)
    requests, mapping = prepare(panel, protocol["controls"], ledgers)
    identity = {"format": "dax-rollup-evidence/1", "protocol_sha256": input_hash(protocol),
                "generations_sha256": input_hash(read_json(args.generations)), "assignments": mapping}
    if args.command == "record":
        natives = capture(requests, args.cache, args.workers, protocol["engine_version"])
    else:
        archive = read_json(args.native)
        if any(archive.get(k) != v for k, v in identity.items()):
            raise ValueError("The native archive and the frozen study inputs differ.")
        natives = archive["observations"]
        if set(natives) != set(requests) or archive["observations_sha256"] != input_hash(natives):
            raise ValueError("Native records are missing, modified or duplicated.")
    records, controls = evaluate_panel(protocol, ledgers, panel, mapping, natives)
    summary = analyze(records, protocol["screen_mixed_detail"])
    with new_directory(args.out) as out:
        write_json(out / "summary.json", summary)
        write_json(out / "controls.json", controls)
        (out / "REPORT.md").write_text(markdown(summary).rstrip() + "\n", encoding="utf-8", newline="\n")
        if args.command == "record":
            write_json(out / "native.json", {**identity, "observations_sha256": input_hash(natives), "observations": natives})
    print(f"Verified {len(panel)} responses, {len(requests)} distinct native requests and {len(controls)} controls.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    record = sub.add_parser("record", help="Run Microsoft Tabular on Windows, with resumable native capture.")
    record.add_argument("--cache", type=Path, default=ROOT / "runs/rollup-transfer-cache")
    record.add_argument("--workers", choices=(1, 2), type=int, default=1)
    replay = sub.add_parser("replay", help="Reconstruct and validate the native evidence offline.")
    replay.add_argument("--native", type=Path, default=HERE / "evidence/native.json")
    for command in (record, replay):
        command.add_argument("--out", required=True, type=Path)
        command.add_argument("--generations", type=Path, default=HERE / "evidence/generations.json")
    execute(parser.parse_args())


if __name__ == "__main__":
    main()
