"""Rebuild the self-contained Huai Street case from its frozen ledger and engine record."""
import argparse
from datetime import date
from html import escape
from importlib import import_module
from pathlib import Path
from string import Template
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
# The benchmark analysis also uses the module name study. Give the frozen runner its qualified name.
study = import_module("studies.matrix-context.frozen.study")
from ledger import read_file

PAGE = ROOT / "docs/huai-street/index.html"
TEMPLATE = ROOT / "src/web_assets/huai-street.html"


def percent(value):
    if value is None:
        return "BLANK"
    number = f"{value * 100:.2f}".rstrip("0").rstrip(".")
    return number.replace("-", "−") + "%"


def day_label(value):
    day = date.fromisoformat(value)
    months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    return f"{months[day.month - 1]} {day.day}"


def table_row(label, *values):
    cells = "".join(f"<td>{escape(str(value))}</td>" for value in values)
    return f'<tr><th scope="row">{escape(str(label))}</th>{cells}</tr>'


def key(cell):
    return cell["store"], cell["day"], cell["store_rolled"], cell["day_rolled"]


def build():
    protocol = read_file(HERE / "protocol.json")
    scheduled = {f"{identity['ledger']}-{identity['model']}": (identity, request, domain)
                 for identity, request, domain in study.plans(protocol, HERE)}
    evidence = HERE / "evidence"
    manifest = study.load_manifest(evidence, protocol, scheduled)
    name = "weights-qwen"
    identity, request, domain = scheduled[name]
    _, review, _ = study.reread(protocol, identity, request, domain, manifest[name], evidence / f"{name}.json")
    if review is None:
        raise ValueError("The frozen case has no valid native observation.")
    axes = review["axes"]
    for axis in axes.values():
        counts = axis["matrix"]["summary"]
        if counts["scored"] != domain["expected_cells"] or counts["unexpected"] or counts["candidate_error"]:
            raise ValueError("The case needs one scored numeric or BLANK result per planned coordinate.")
    fact = {key(c): c for c in axes["fact"]["matrix"]["cells"]}
    dimension = axes["dimension"]["matrix"]["cells"]
    days = sorted((c for c in dimension if c["level"] == "detail"), key=lambda c: c["day"])
    total, = (c for c in dimension if c["level"] == "total")
    if len(days) != 3 or any(c["state"] != "passed" for c in days):
        raise ValueError("The opening question requires three correct archived daily margins.")
    receipts = sorted(request["case"]["tables"]["Sales"], key=lambda r: (r["SaleDate"], r["LineID"]))
    preview = []
    for cell in days:
        preview.append(table_row(day_label(cell["day"]), percent(cell["native"]["CandidateValue"])))
    sales = [table_row(r["LineID"], day_label(r["SaleDate"]), r["Revenue"], r["Cost"]) for r in receipts]
    axis_rows = []
    for day in dimension:
        label = day_label(day["day"]) if day["level"] == "detail" else (
            "Store subtotal" if day["level"] == "subtotal" else "Grand total")
        axis_rows.append(table_row(label, percent(day["expected"]),
                                   percent(fact[key(day)]["native"]["CandidateValue"]),
                                   percent(day["native"]["CandidateValue"])))
    expected = percent(total["expected"])
    revenue, cost = total["revenue"], total["cost"]
    mean = sum(c["expected"] for c in days) / len(days)
    return Template(TEMPLATE.read_text(encoding="utf-8")).substitute(
        preview_rows="\n".join(preview), sales_rows="\n".join(sales), axis_rows="\n".join(axis_rows),
        rate=expected, actual=percent(total["native"]["CandidateValue"]), simple_mean=percent(mean),
        revenue=revenue, cost=cost, profit=revenue - cost, receipt_count=len(receipts),
        detail_fact_dates=fact[key(days[0])]["native"]["VisibleDimensionDates"],
        detail_dim_dates=days[0]["native"]["VisibleDimensionDates"],
        total_dim_dates=total["native"]["VisibleDimensionDates"],
        engine=escape(review["version"]), timestamp=escape(review["recorded_utc"]),
        expression=escape(request["formula"]), evidence_hash=escape(manifest[name]["native_sha256"]),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--out", type=Path, help="Write the single HTML file here (default: published page)")
    action.add_argument("--check", action="store_true", help="Compare the published page with a fresh rendering")
    args = parser.parse_args()
    result = build().encode("utf-8")
    if args.check:
        if PAGE.read_bytes() != result:
            parser.exit(1, "Published case differs from the frozen evidence or the template.\n")
        print("Huai Street case matches frozen evidence.")
        return
    output = args.out or PAGE
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(result)
    print(output)


if __name__ == "__main__":
    main()
