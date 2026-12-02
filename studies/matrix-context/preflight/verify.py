"""Check semantic row keys, evidence and paired scores in this fixed matrix demonstration."""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def equal(actual, expected):
    if expected is None or actual is None:
        return expected is actual
    return abs(actual - expected) <= 1e-8


def keyed(rows):
    seen = {}
    for row in rows:
        key = row["Store"], row["Day"], row["StoreRolled"], row["DayRolled"]
        check(key not in seen, f"Duplicate row {key}")
        seen[key] = row
    return seen


def verify(folder, repository, result_path):
    fixture = read(folder / "fixture.json")
    result = read(result_path)
    archived = {row["id"]: row for row in read(repository / "studies/benchmark/artifacts/generations.json")}
    cohort = read(repository / "studies/external-pilot/cohort.json")
    proposals = {entry["sample"]: entry for entry in cohort["entries"]}
    formulas = cohort["formulas"]
    axis = result["dateAxis"]
    check(axis in {"fact", "dimension"}, "Unknown date axis.")
    files = ["fixture.json", f"matrix-{axis}.dax", f"scalar-{axis}.dax"]
    # read_text uses universal newlines and utf-8-sig strips an optional UTF-8 BOM.
    hashes = {name: sha256((folder / name).read_text(encoding="utf-8-sig").encode("utf-8")).hexdigest()
              for name in files}
    check(hashes == result["inputTextSha256"], "Input text digest mismatch in fixture or DAX query.")
    axis_col = "'Sales'[SaleDate]" if axis == "fact" else "'D'[Date]"
    sentinel = f"IF(ISINSCOPE('Sales'[Store]), 10, 0) + IF(ISINSCOPE({axis_col}), 1, 0)"
    check(sentinel == result["scopeExpression"], "Recorded hierarchy expression differs from date axis.")
    names = {"initial-qwen-coder-7b-07": "QwenDraft", "initial-phi4-mini-07": "PhiDraft"}
    check(len(result["models"]) == len(names) and {v["sample"]: v["measure"] for v in result["models"]} == names,
          "Archived model IDs do not match their DAX measure names.")
    for model in result["models"]:
        ident = model["sample"]
        raw = archived[ident]["raw"].encode("utf-8")
        expression = formulas[proposals[ident]["original"]]["expression"].encode("utf-8")
        check(sha256(raw).hexdigest() == model["rawSha256"], f"Raw model response differs for {ident}")
        check(sha256(expression).hexdigest() == model["expressionSha256"], f"Model expression differs for {ident}")
    sales = fixture["case"]["tables"]["Sales"]
    domain = {(v["Store"], v["SaleDate"], False, False) for v in sales}
    domain.update((v["Store"], None, False, True) for v in sales)
    domain.add((None, None, True, True))
    views = {name: keyed(result[name]) for name in ("matrix", "scalar")}
    scores = {name: {"QwenValue": 0, "PhiValue": 0} for name in views}
    for name, rows in views.items():
        check(rows.keys() == domain, f"Missing or unexpected {name} row")
        for key, row in rows.items():
            store, day, store_rolled, day_rolled = key
            tx = [v for v in sales if (store_rolled or store == v["Store"])
                  and (day_rolled or day == v["SaleDate"])]
            ids = ",".join(str(v) for v in sorted(i["LineID"] for i in tx))
            check(row["LineIDs"] == ids and row["RowsPresent"] == len(tx), f"Wrong transaction evidence {name} {key}")
            date_count = 1 if axis == "dimension" and not day_rolled else len(fixture["case"]["tables"]["D"])
            check(row["VisibleDimensionDates"] == date_count, f"Unexpected visible dates {name} {key}")
            scope_code = (10 * (not store_rolled) + (not day_rolled)) if name == "matrix" else 0
            check(row["ScopeValue"] == scope_code, f"Unexpected grouping context {name} {key}")
            revenue, cost = sum(v["Revenue"] for v in tx), sum(v["Cost"] for v in tx)
            expected = float(Fraction(revenue - cost, revenue)) if revenue else None
            check(equal(row["MarginValue"], expected), f"Native reference differs from transactions {name} {key}")
            for model in scores[name]:
                scores[name][model] += equal(row[model], expected)
    paired = {model: sum(not equal(views["matrix"][key][model], views["scalar"][key][model]) for key in domain)
              for model in scores["matrix"]}
    print(json.dumps({"engine": result["version"], "date_axis": axis, "paired_contexts": len(domain), "passes": scores,
                      "different_paired_values": paired}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("record", type=Path)
    args = parser.parse_args()
    verify(Path(__file__).resolve().parent, args.repo, args.record)
