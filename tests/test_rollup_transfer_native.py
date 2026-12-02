from copy import deepcopy
import importlib.util
from pathlib import Path
import unittest

if not __package__:
    import _checkout

from daxlab import input_hash


MODULE = Path(__file__).resolve().parents[1] / "studies/rollup-transfer/native_matrix.py"
SPEC = importlib.util.spec_from_file_location("rollup_transfer_native", MODULE)
matrix = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(matrix)

# Engineering fixture only. Two stores share a customer and a trading day; the next day has zero sales.
SALES = [
    {"LineID": 5, "SaleDate": "2004-02-04", "Store": "A", "CustomerID": "K", "Revenue": 80, "Cost": 30},
    {"LineID": 2, "SaleDate": "2004-02-04", "Store": "B", "CustomerID": "K", "Revenue": 20, "Cost": 12},
    {"LineID": 9, "SaleDate": "2004-02-05", "Store": "B", "CustomerID": "J", "Revenue": 0, "Cost": 8},
]
MEMBERS = [("A", "2004-02-04", "5"), ("A", None, "5"), ("B", "2004-02-04", "2"),
           ("B", "2004-02-05", "9"), ("B", None, "2,9"), (None, None, "2,5,9")]
ANSWERS = {
    "revenue": (80, 80, 20, 0, 20, 100),
    "margin": (.625, .625, .4, None, 0, .5),
    "customers": (1, 1, 1, 1, 2, 2),
    "days": (1, 1, 1, 1, 2, 2),
    "mean_day": (80, 80, 20, 0, 10, 50),
    "peak_day": (80, 80, 20, 0, 20, 100),
}


def engineering_recording(task):
    rows = []
    for (store, day, ids), answer in zip(MEMBERS, ANSWERS[task], strict=True):
        rows.append({
            "Store": store, "Day": day, "StoreRolled": store is None, "DayRolled": day is None,
            "RowsPresent": len(ids.split(",")), "LineIDs": ids,
            "VisibleDimensionDates": 1 if day else 29, "ScopeValue": 10 * (store is not None) + (day is not None),
            "MarginValue": answer, "CandidateValue": answer, "CandidateError": False,
        })
    return {"input_sha256": input_hash(matrix.build_request(task, SALES, "1")),
            "recorded_utc": "2004-02-29T00:00:00+00:00",
            "result": {"engine": matrix.ENGINE, "version": "fixture", "definition_error": None,
                       "axes": {"dimension": {"matrix": {"rows": rows, "errors": []},
                                              "scalar": {"rows": [], "errors": []}}}}}


class RollupTransferNativeTests(unittest.TestCase):
    def test_request_and_oracles(self):
        for task, answers in ANSWERS.items():
            with self.subTest(task=task):
                req = matrix.build_request(task, SALES, "1")
                self.assertEqual(req["case"]["tables"]["D"][-1], {"Date": "2004-02-29"})
                self.assertIn("ROLLUPADDISSUBTOTAL", req["queries"]["dimension"]["matrix"][0])
                self.assertEqual(req["queries"]["dimension"]["scalar"], [])
                cells = matrix.score(task, SALES, engineering_recording(task), formula="1")
                self.assertEqual([c["expected"] for c in cells], list(answers))
                self.assertTrue(all(c["state"] == "pass" for c in cells))

    def test_candidate_failures_are_separate_from_invalid_observations(self):
        native = engineering_recording("margin")
        rows = native["result"]["axes"]["dimension"]["matrix"]["rows"]
        rows[3]["CandidateValue"] = 0
        rows[-1].update(CandidateValue=None, CandidateError=True)
        cells = matrix.score("margin", SALES, native)
        self.assertEqual(cells[3]["state"], "wrong")
        self.assertEqual(cells[-1]["state"], "candidate_error")
        native["result"]["definition_error"] = "Unresolved name"
        for row in rows:
            row.update(CandidateValue=None, CandidateError=False)
        self.assertEqual({c["state"] for c in matrix.score("margin", SALES, native)}, {"definition_error"})
        with self.assertRaises(ValueError):
            matrix.score("margin", SALES, native, formula="2")

    def test_evidence_mismatches_invalidate_the_recording(self):
        original = engineering_recording("customers")
        for mutate in (
                lambda group: group["rows"].pop(),
                lambda group: group["rows"].append(dict(group["rows"][0])),
                lambda group: group["rows"][0].update(Store="unknown"),
                lambda group: group["rows"][0].update(LineIDs="2"),
                lambda group: group["rows"][0].update(RowsPresent=5),
                lambda group: group["rows"][0].update(ScopeValue=0),
                lambda group: group["rows"][1].update(VisibleDimensionDates=1),
                lambda group: group["rows"][1].update(MarginValue=42),
                lambda group: group["errors"].append({"batch": 0, "message": "query failure"})):
            native = deepcopy(original)
            mutate(native["result"]["axes"]["dimension"]["matrix"])
            with self.assertRaises(ValueError):
                matrix.score("customers", SALES, native)


if __name__ == "__main__":
    unittest.main()
