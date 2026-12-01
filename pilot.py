"""Replay or run the customer-count calibration case using only the standard library."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
CONTROLS = {
    "distinct-customers": set(),
    "sum-of-store-counts": {("cross_store_repeat", "total")},
}


def model_prompt(task_number):
    guide = (ROOT / "两周预实验题单.md").read_text(encoding="utf-8-sig")
    start = "## 发给模型的题面"
    end = "## 独立评审用例"
    if start not in guide or end not in guide:
        raise ValueError("Cannot locate the public task definitions")
    public = guide.split(start, 1)[1].split(end, 1)[0].strip()
    common, table = public.split("\n\n", 1)
    prefix = f"| {task_number:02} "
    for row in table.splitlines():
        if row.startswith(prefix):
            task = row.strip("| ").split("|", 1)[1].strip()
            instruction = "仅返回一个可放在度量值等号右侧的 DAX 表达式。"
            return "\n\n".join([common.replace("每次发送一题，附上本段通用约定。", ""), task, instruction])
    raise ValueError(f"No task definition found for {task_number:02}")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def load_cases():
    spec = read_json(ROOT / "cases/customer-store.json")
    cases = []
    seen = set()
    for variant in spec["variants"]:
        key = variant["id"]
        rows = spec["base"] + variant["additions"]
        if key in seen or not rows:
            raise ValueError(f"Invalid scenario: {key}")
        seen.add(key)
        if any(not row[c] for row in rows for c in ("OrderID", "Store", "CustomerID")):
            raise ValueError(f"Empty identifier in {key}")
        if len({row["OrderID"] for row in rows}) != len(rows):
            raise ValueError(f"Duplicate order in {key}")
        stores = sorted({row["Store"] for row in rows})
        if "total" in stores:
            raise ValueError("Store ID 'total' is reserved for the company total")
        cases.append({"id": key, "rows": rows, "stores": stores})
    return cases


def input_hash(formula, cases):
    payload = json.dumps([formula.strip(), cases], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def expected_values(cases):
    expected = {}
    for case in cases:
        rows = case["rows"]
        expected[case["id"], "total"] = len({row["CustomerID"] for row in rows})
        for store in case["stores"]:
            buyers = {row["CustomerID"] for row in rows if row["Store"] == store}
            expected[case["id"], store] = len(buyers)
    return expected


def compare(record, cases):
    if record["input_sha256"] != input_hash(record["formula"], cases):
        raise ValueError("The formula or fixture differs from the recorded input")
    expected = expected_values(cases)
    actual = {}
    for case in record["cases"]:
        for cell in case["values"]:
            key = (case["id"], cell["scope"])
            if key in actual:
                raise ValueError(f"Duplicate cell {key}")
            value = cell["value"]
            if value is not None and type(value) not in (float, int):
                raise ValueError(f"Non-numeric engine result at {key}: {value!r}")
            actual[key] = value
    if actual.keys() != expected.keys():
        raise ValueError("Engine output is missing expected cells or contains unexpected ones")
    failed = set()
    print("scenario             scope    expected    actual")
    for key, target in expected.items():
        value = actual[key]
        flag = ""
        if value != target:
            failed.add(key)
            flag = "  <-- difference"
        print(f"{key[0]:20} {key[1]:7} {target:9} {str(value):>9}{flag}")
    return failed


def replay():
    cases = load_cases()
    for name, anticipated in CONTROLS.items():
        record = read_json(ROOT / f"recordings/{name}.json")
        formula = (ROOT / f"formulas/{name}.dax").read_text(encoding="utf-8-sig").strip()
        if record["formula"].strip() != formula:
            raise ValueError(f"Recorded formula differs from formulas/{name}.dax")
        print(f"\n{name} | recorded: {record['engine']} {record['version']}")
        if compare(record, cases) != anticipated:
            raise ValueError(f"Unexpected result for calibration control: {name}")
    print("\nBoth calibration controls reproduced.")
    return 0


def run(formula_path, save):
    if os.name != "nt":
        raise ValueError("Live execution uses Excel for Windows. Use 'replay' on this system.")
    shell = shutil.which("powershell.exe") or shutil.which("pwsh.exe")
    if not shell:
        raise ValueError("PowerShell was not found")
    cases = load_cases()
    formula = formula_path.read_text(encoding="utf-8-sig").strip()
    if not formula:
        raise ValueError("Supply one DAX measure expression")
    with tempfile.TemporaryDirectory(prefix="dax-pilot-") as temp:
        request = Path(temp) / "request.json"
        result = Path(temp) / "result.json"
        request.write_text(json.dumps({"formula": formula, "cases": cases}), encoding="utf-8")
        subprocess.run([
            shell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", str(ROOT / "run-dax.ps1"), "-RequestPath", str(request),
            "-ResultPath", str(result),
        ], check=True)
        record = read_json(result)
    record.update(formula=formula, input_sha256=input_hash(formula, cases))
    print(f"Live: {record['engine']} {record['version']}")
    failed = compare(record, cases)
    if save:
        save.parent.mkdir(parents=True, exist_ok=True)
        save.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Cells with a difference: {len(failed)}")
    return int(bool(failed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("replay", help="Compare both recorded controls to a fresh reference")
    prompt = commands.add_parser("prompt", help="Print one task without its assessment examples")
    prompt.add_argument("--task", type=int, choices=range(1, 13), default=1)
    prompt.add_argument("--out", type=Path, help="Write the prompt to a UTF-8 text file")
    live = commands.add_parser("run", help="Check a formula against a fresh local Excel data model")
    live.add_argument("--formula", type=Path, required=True)
    live.add_argument("--save", type=Path, help="Save the new engine record to this file")
    args = parser.parse_args()
    if args.command == "replay":
        return replay()
    if args.command == "prompt":
        prompt_text = model_prompt(args.task)
        if args.out:
            args.out.write_text(prompt_text + "\n", encoding="utf-8")
        else:
            if not sys.stdout.isatty():
                sys.stdout.reconfigure(encoding="utf-8")
            print(prompt_text)
        return 0
    return run(args.formula, args.save)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(2)
