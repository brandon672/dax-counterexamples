"""One-day store close acceptance example. Replay by default, or run the native engine with --live."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

# Allow executing this example directly from a fresh checkout.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from daxlab import read_json, run_engine
from experiment import index_recording


ARCHIVED = Path(__file__).with_name("daily-close-record.json")
DAY = "2025-05-20"
CASE = "single-trading-day"
TASK = "daily-close-example"
COUNT = "COALESCE(DISTINCTCOUNT('Sales'[CustomerID]), 0)"
STATUS_FIRST = f"IF(SELECTEDVALUE('StoreClose'[IsComplete]) = 1, {COUNT}, BLANK())"
# Independent acceptance values for the status-first report, enumerated from the
# contract before querying either DAX measure. A/B/C/D are synthetic, open stores.
EXPECTED = {"A": 2, "B": 0, "C": None, "D": None}


def request():
    stores = [
        {"Store": "A", "BusinessDate": DAY, "IsOpen": 1, "IsComplete": 1},
        {"Store": "B", "BusinessDate": DAY, "IsOpen": 1, "IsComplete": 1},
        {"Store": "C", "BusinessDate": DAY, "IsOpen": 1, "IsComplete": 0},
        {"Store": "D", "BusinessDate": DAY, "IsOpen": 1, "IsComplete": 0},
    ]
    sales = [{"OrderID": i, "Store": store, "BusinessDate": DAY, "CustomerID": customer}
             for i, (store, customer) in enumerate([("A", "X"), ("A", "X"), ("A", "Y"), ("D", "Z")], 1)]
    scopes = [{"id": store["Store"], "filters": [
        {"table": "StoreClose", "column": "Store", "values": [store["Store"]]}]} for store in stores]
    # For a single trading day Store alone identifies a status row.
    definition = {
        "id": TASK, "measure_table": "Sales",
        "schema": {"StoreClose": {"Store": "string", "BusinessDate": "dateTime", "IsOpen": "int64", "IsComplete": "int64"},
                   "Sales": {"OrderID": "int64", "Store": "string", "BusinessDate": "dateTime", "CustomerID": "string"}},
        "relationships": [{"fromTable": "Sales", "fromColumn": "Store", "toTable": "StoreClose",
                           "toColumn": "Store", "active": True}],
        "cases": [{"id": CASE, "tables": {"StoreClose": stores, "Sales": sales}, "scopes": scopes}],
    }
    return {"protocol": 2, "tasks": [definition], "formulas": [
        {"id": "transactions-only", "task": TASK, "expression": COUNT},
        {"id": "status-first", "task": TASK, "expression": STATUS_FIRST}]}


def compare(req, record):
    observed, errors = index_recording(req, record)
    if errors:
        raise ValueError("A DAX formula failed to execute in this acceptance example")
    case = req["tasks"][0]["cases"][0]
    tables = case["tables"]
    result = []
    for marker in tables["StoreClose"]:
        store = marker["Store"]
        expected = EXPECTED[store]
        actual = observed["status-first", case["id"], store]
        if actual != expected:
            raise ValueError(f"Status-first measure disagrees with the acceptance value at store {store}")
        result.append({
            "store": store, "complete": marker["IsComplete"] == 1,
            "transactions": sum(row["Store"] == store for row in tables["Sales"]),
            "expected": expected, "transactions_only": observed["transactions-only", case["id"], store],
            "status_first": actual, "report_display": "Pending confirmation" if actual is None else str(actual),
        })
    return result


def report(rows, record):
    def display(value):
        return "BLANK" if value is None else str(value)

    lines = [
        "# A daily customer count for four stores", "",
        "The project initiator asked whether Store C had made no sales or had simply failed to report. "
        "Codex built this four-store example, including the two DAX measures and expected values, "
        "from that distinction. It is a separate example from the 12-task benchmark.", "",
        f"All four stores were open on {DAY}. StoreClose has one row per store. Its IsComplete flag comes "
        "from the reporting process. Sales has one row per transaction. For this single trading day, "
        "StoreClose filters Sales by store.", "",
        "| Store | Submission complete | Sales rows | Expected | Transactions only | Check status first | Report display |",
        "| --- | --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for r in rows:
        lines.append(f"| {r['store']} | {'Yes' if r['complete'] else 'No'} | {r['transactions']} | "
                     f"{display(r['expected'])} | {display(r['transactions_only'])} | "
                     f"{display(r['status_first'])} | {r['report_display']} |")
    lines += [
        "", "X bought twice at Store A and Y bought once, so the distinct count is two. B and C both have "
        "zero transaction rows, but only B confirmed its submission. D has one sale on file and still has "
        "an unconfirmed submission. The DAX measure returns BLANK for C and D. The report displays "
        "“Pending confirmation” for those two cells.", "",
        f"Recorded on {record['result']['engine']} {record['result']['version']} at {record['recorded_utc']}.",
    ]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="Run the fixture on the local Power BI engine")
    mode.add_argument("--record", type=Path, help="Replay a different native recording")
    parser.add_argument("--save-record", type=Path, help="With --live, save the checked native response to a new file")
    args = parser.parse_args(argv)
    if args.save_record and not args.live:
        parser.error("--save-record requires --live")
    if args.save_record and args.save_record.exists():
        parser.error("Choose a new path for --save-record")
    req = request()
    try:
        record = run_engine(req) if args.live else read_json(args.record or ARCHIVED)
        rows = compare(req, record)
        if args.save_record:
            content = json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
            with args.save_record.open("x", encoding="utf-8", newline="\n") as handle:
                handle.write(content)
        print(report(rows, record))
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        parser.exit(2, f"Daily close check failed: {error}\n")


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    main()
