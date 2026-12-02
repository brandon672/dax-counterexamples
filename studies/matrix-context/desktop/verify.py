"""Compare Power BI's captured query, its replay and the displayed Matrix cells."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
AXES = {"fact": "Sales[SaleDate]", "dimension": "D[Date]"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def same_number(actual, expected):
    if actual is None or expected is None:
        return actual is expected
    return (type(actual) in (int, float) and type(expected) in (int, float)
            and math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-12))


def index_rows(pairs, label):
    result = {}
    for key, row in pairs:
        require(key not in result, f"{label}: duplicate coordinate {key!r}")
        result[key] = row
    return result


def same_keys(observed, expected, label):
    missing = expected.keys() - observed.keys()
    extra = observed.keys() - expected.keys()
    require(not missing and not extra, f"{label}: missing {missing!r}, unexpected {extra!r}")


def stage_key(row):
    return (row["store"], row["day"], row["store_rolled"], row["day_rolled"])


def query_key(row, date_field):
    store_roll, day_roll = row["[IsGrandTotalRowTotal]"], row["[IsDM1Total]"]
    require(type(store_roll) is bool and type(day_roll) is bool, "Invalid rollup flag")
    return row["Sales[Store]"], row[date_field], store_roll, day_roll


def display_cells(rows, stores):
    require(rows[0] == ["Store", "Reference", "Qwen", "Transactions"], "Visual column headings changed")
    store = None
    for label, reference, qwen, count in rows[1:]:
        if label == "总计":
            key = None, None, True, True
        elif label in stores:
            store = label
            key = store, None, False, True
        else:
            require(store is not None and re.fullmatch(r"\d{4}-\d{2}-\d{2}", label),
                    f"Unrecognized visual row {label!r}")
            key = store, label, False, False
        yield key, (reference, qwen, count)


def formatted(value):
    return "" if value is None else f"{value:.1%}"


def capture_queries(events):
    by_id = {event["id"]: event for event in events}
    require(len(by_id) == len(events), "Duplicate Performance Analyzer event ID")
    for event in events:
        if event["name"] != "Execute DAX Query":
            continue
        current = event
        ancestors = set()
        while current["name"] != "Visual Container Lifecycle":
            parent = current["parentId"]
            require(parent not in ancestors, "Cycle in Performance Analyzer events")
            ancestors.add(parent)
            current = by_id[parent]
        visual = current["metrics"]
        require(visual["visualType"] == "pivotTable", "Performance event is not a Matrix")
        yield visual["visualTitle"], (event["metrics"], visual["visualId"])


def verify(replay_dir=None):
    observed = load(HERE / "observations.json")
    require(observed["format"] == "dax-matrix-desktop/1", "Unknown observation format")
    evaluation = load(HERE.parent / "example" / "evaluation.json")
    model = load(HERE / "Matrix.SemanticModel" / "model.bim")["model"]
    sales = next(t for t in model["tables"] if t["name"] == "Sales")
    candidate = next(m["expression"] for m in sales["measures"] if m["name"] == "Qwen")
    require(hashlib.sha256(candidate.encode()).hexdigest() == evaluation["expression_sha256"],
            "Model candidate differs from the frozen evaluation")
    captures = index_rows(capture_queries(load(HERE / "performance.json")["events"]), "capture")
    require(set(captures) == set(AXES.values()), "Expected exactly the two date-axis captures")
    require(set(observed["axes"]) == set(AXES), "Expected both observed axes")

    with ZipFile(HERE / "Matrix.pbix") as pbix:
        require(pbix.getinfo("DataModel").file_size > 0, "PBIX has no embedded model")
        for axis, date_field in AXES.items():
            metrics, visual_id = captures[date_field]
            visual_file = next(n for n in pbix.namelist() if n.endswith(f"/{visual_id}/visual.json"))
            visual = json.loads(pbix.read(visual_file))["visual"]
            roles = visual["query"]["queryState"]
            fields = {role: [p["queryRef"] for p in roles[role]["projections"]]
                      for role in ("Rows", "Values")}
            require(visual["visualType"] == "pivotTable"
                    and fields["Rows"] == ["Sales.Store", date_field.replace("[", ".")[:-1]]
                    and fields["Values"] == ["Sales.Reference", "Sales.Qwen", "Sales.Transactions"],
                    f"{axis}: PBIX visual differs from captured fields")
            query = (HERE / (axis + ".dax")).read_text(encoding="utf-8-sig")
            require(query.removeprefix("// DAX Query\n").strip() == metrics["QueryText"].replace("\r\n", "\n").strip(),
                    f"{axis}: saved DAX differs from the Performance Analyzer export")
            stage = evaluation["axes"][axis]["matrix"]
            expected = index_rows(((stage_key(r), r) for r in stage["cells"]), axis + " stage 1")
            dataset = observed["axes"][axis]
            source_rows = dataset["query_result"]
            if replay_dir is not None:
                source_rows = load(replay_dir / (axis + ".json"))
            actual = index_rows(((query_key(r, date_field), r) for r in source_rows), axis + " query")
            stores = {k[0] for k in expected if k[0] is not None}
            displayed = index_rows(display_cells(dataset["display_rows"], stores), axis + " display")
            same_keys(actual, expected, axis + " query")
            same_keys(displayed, expected, axis + " display")
            require(metrics["RowCount"] == len(expected), f"{axis}: captured row count differs")
            matches = 0
            for key, cell in expected.items():
                row = actual[key]
                native = cell["native"]
                amount, qwen, count = row["[Reference]"], row["[Qwen]"], row["[Transactions]"]
                require(native["CandidateError"] is False, f"{axis} {key}: unexpected native error")
                require(type(count) is int and count == len(cell["line_ids"]) == native["RowsPresent"],
                        f"{axis} {key}: transaction count differs")
                require(same_number(amount, cell["expected"]) and same_number(amount, native["MarginValue"]),
                        f"{axis} {key}: reference differs")
                require(same_number(qwen, native["CandidateValue"]), f"{axis} {key}: Qwen differs")
                require(displayed[key] == (formatted(amount), formatted(qwen), str(count)),
                        f"{axis} {key}: displayed cells differ")
                matches += same_number(qwen, amount)
            require(matches == stage["summary"]["passed"], f"{axis}: stage 1 match count differs")
            print(f"{axis}: {len(expected)} coordinates agree across evaluation, query and display; "
                  f"Qwen matches the reference in {matches}/{len(expected)}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay-dir", type=Path, help="Use fresh fact.json and dimension.json from replay.ps1")
    try:
        verify(parser.parse_args().replay_dir)
    except (OSError, ValueError, KeyError, TypeError, IndexError, StopIteration) as error:
        sys.exit(f"Verification failed: {error}")
