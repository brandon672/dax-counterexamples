"""Self-contained English matrix report for a scored, locked task-07 evaluation."""
import json
from pathlib import Path

from matrix_score import AXES, COORDINATE, EXAMPLE_DIGEST, EXAMPLE_STORES, STATES, _number


ASSETS = Path(__file__).resolve().parent / "web_assets"


def _observed(cell, definition_error):
    native = cell.get("native")
    result = {"state": cell["state"], "visible_expected": cell["expected_visible_dates"],
              "scope_expected": cell["expected_scope"]}
    if native is not None:
        if definition_error is None and not native["CandidateError"]:
            result["value"] = _number(native["CandidateValue"])
        result.update(reference=_number(native["MarginValue"]), visible=native["VisibleDimensionDates"],
                      scope=native["ScopeValue"], ids=native["LineIDs"], rows=native["RowsPresent"])
    if "batch" in cell:
        result["batch_number"] = cell["batch"] + 1
    for key in ("evidence_mismatches", "row_count"):
        if key in cell and (key != "evidence_mismatches" or cell[key]):
            result[key] = cell[key]
    return result


def _coordinate(cell):
    return {"store": cell["store"], "day": cell["day"], "level": cell["level"],
            "ids": [str(i) for i in cell["line_ids"]], "expected": _number(cell["expected"]),
            "revenue": str(cell["revenue"]), "cost": str(cell["cost"])}


def render(evaluation, envelope, candidate):
    """Render an offline page; evaluation must belong to the verified lock and candidate."""
    draft = envelope["history"][-1]["draft"]
    views = {}
    coordinates = []
    for axis, layouts in evaluation["axes"].items():
        views[axis] = {}
        for layout, view in layouts.items():
            if not coordinates:
                coordinates = [_coordinate(cell) for cell in view["cells"]]
            summary = view["summary"]
            views[axis][layout] = {
                "cells": [_observed(c, evaluation["definition_error"]) for c in view["cells"]],
                "summary": summary,
                "pass_label": f"{summary['passed']}/{summary['scored']} passed" if summary["scored"] else "No scorable cells",
                "errors": [{"batch_number": err["batch"] + 1, "message": err["message"]}
                           for err in view["query_errors"]],
                "extra": [{"coordinate": ", ".join(f"{key}={json.dumps(row[key], ensure_ascii=False)}"
                                                 for key in COORDINATE), "row_count": row["row_count"]}
                          for row in view["unexpected_rows"]],
            }
    data = {"title": draft["title"], "expression": candidate["expression"], "source": candidate["source"],
            "expression_sha256": candidate["expression_sha256"],
            "engine": evaluation["engine"], "version": evaluation["version"], "domain": evaluation["domain"],
            "definition_error": evaluation["definition_error"], "axis_names": AXES, "states": STATES,
            "coordinates": coordinates, "views": views,
            "sales": {str(s["LineID"]): [s["Store"], s["SaleDate"], str(s["Revenue"]), str(s["Cost"])]
                      for s in draft["tables"]["Sales"]}}
    # Display names for the published example. Imported ledgers retain their submitted names.
    if envelope["history"][-1]["digest"] == EXAMPLE_DIGEST:
        data["title"] = "Autumn sales at three stores"
        data["store_labels"] = EXAMPLE_STORES
    if candidate["raw"] != candidate["expression"]:
        data["raw"] = candidate["raw"]
    # Keep user input inside the JSON script's text node even in a file opened without CSP.
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    escapes = {"<": "\\u003c", ">": "\\u003e", "&": "\\u0026", "\u2028": "\\u2028", "\u2029": "\\u2029"}
    payload = payload.translate(str.maketrans(escapes))
    html = (ASSETS / "matrix.html").read_text(encoding="utf-8")
    return (html.replace("/* MATRIX_CSS */", (ASSETS / "matrix.css").read_text(encoding="utf-8"))
            .replace("/* MATRIX_JS */", (ASSETS / "matrix.js").read_text(encoding="utf-8"))
            .replace("__MATRIX_PAYLOAD__", payload))
