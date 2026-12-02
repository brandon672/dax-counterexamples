"""按手算结果检查四族业务契约；引擎与候选公式不参与生成期望值。"""

import unittest
from datetime import date, timedelta
from math import isclose

if not __package__:
    import _checkout

from bench_data import tasks, reference


class BusinessBenchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = tasks()
        cls.cases = {c["id"]:c for t in cls.items for c in t["cases"]}

    def test_ledger_structure(self):
        self.assertEqual([t["id"] for t in self.items], [f"{n:02}" for n in range(1,13)])
        self.assertEqual(len({t["family"] for t in self.items}), 4)
        for task in self.items:
            self.assertEqual([c["split"] for c in task["cases"]], ["base","dev","heldout","heldout"])
            for case in task["cases"]:
                self.assertEqual(set(case["tables"]), set(task["schema"]))
                filters = [f for s in case["scopes"] for f in s["filters"]]
                for f in filters:
                    self.assertIn(f["column"], task["schema"][f["table"]])
                    if f["table"] in ("D","Cutoff"):
                        self.assertLessEqual(set(f["values"]), {r["Date"] for r in case["tables"][f["table"]]})
                if "D" in case["tables"]:
                    calendar = [date.fromisoformat(r["Date"]) for r in case["tables"]["D"]]
                    self.assertTrue(all(b-a == timedelta(days=1) for a,b in zip(calendar,calendar[1:])))
                for link in task["relationships"]:
                    parent = [r[link["toColumn"]] for r in case["tables"][link["toTable"]]]
                    child = [r[link["fromColumn"]] for r in case["tables"][link["fromTable"]]]
                    self.assertEqual(len(parent), len(set(parent)))
                    self.assertLessEqual(set(child), set(parent))
                if task["id"] in ("05","11","12"):
                    orders = {r["OrderID"]:r["OrderDate"] for r in case["tables"]["Orders"]}
                    table, when = ("P","ReceiptDate") if task["id"]=="05" else ("R","RefundDate")
                    for event in case["tables"][table]:
                        self.assertGreaterEqual(event[when], orders[event["OrderID"]])

    def test_hand_calculated_results(self):
        anchors = {
            "01-base": {"all":2,"store-A":2,"store-B":1,"store-C":0},
            "01-dev": {"all":3}, "01-hold-a":{"all":2}, "01-hold-b":{"store-A":0,"all":3},
            "02-base": {"jan":1,"feb":2,"jan-feb":2,"mar":0}, "02-dev":{"jan":2},
            "02-hold-a": {"feb":0,"mar":2}, "02-hold-b":{"feb":0,"mar":2},
            "03-base": {"feb":2,"feb-A":1,"feb-B":2}, "03-dev":{"feb-B":2},
            "03-hold-a": {"jan":0,"feb":1,"feb-B":1}, "03-hold-b":{"feb-A":1,"feb-B":1,"feb":2},
            "04-base": {"jan":0,"feb":100,"mar":50}, "04-dev":{"feb":20,"mar":130},
            "04-hold-a": {"jan":7,"feb":38}, "04-hold-b":{"mar":29,"apr":11},
            "05-base": {"jan":100,"feb":90,"jan-feb":190}, "05-dev":{"feb":105},
            "05-hold-a": {"jan":60,"feb":30,"mar":0}, "05-hold-b":{"feb":12,"mar":72},
            "06-base": {"gap":160,"gap-A":60,"gap-B":100,"before":0}, "06-dev":{"gap-A":67},
            "06-hold-a": {"gap":20,"mar-end":42}, "06-hold-b":{"gap-B":23,"gap":30},
            "07-base": {"jan":.17,"jan-A":.8,"feb":None}, "07-dev":{"jan":.16},
            "07-hold-a": {"feb":26/48,"feb-B":.75,"mar":None}, "07-hold-b":{"jan":None,"feb":.9},
            "08-base": {"jan":.4,"feb":.4,"jan-feb":.4}, "08-dev":{"jan-feb":None},
            "08-hold-a": {"feb":0,"mar":4/15}, "08-hold-b":{"feb":None,"mar":.8},
            "09-base": {"jan-A":15,"jan-B":None,"jan":100*(80/180 - .25)}, "09-dev":{"jan-B":0},
            "09-hold-a": {"feb":-25,"mar":None}, "09-hold-b":{"jan":30,"feb":40},
            "10-base": {"jan":15,"feb":5,"jan-feb":20}, "10-dev":{"feb":10},
            "10-hold-a": {"jan":0,"feb":18}, "10-hold-b":{"mar":5},
            "11-base": {"jan":1/3,"feb":0,"mar":None}, "11-dev":{"jan":2/3},
            "11-hold-a": {"jan":1,"feb":.5}, "11-hold-b":{"feb":0,"mar":1},
            "12-base": {"jan-30":None,"jan-31":.5,"jan-feb1":2/3}, "12-dev":{"jan-31":1},
            "12-hold-a": {"feb-mar1":None,"feb-mar3":.5,"feb-apr30":1/3},
            "12-hold-b": {"jan-mar31":1,"feb-mar3":.5,"feb-apr30":2/3},
        }
        self.assertEqual(set(anchors),set(self.cases))
        for case_id, expectations in anchors.items():
            case = self.cases[case_id]
            scopes = {s["id"]:s for s in case["scopes"]}
            for key, expected in expectations.items():
                with self.subTest(case=case_id,scope=key):
                    actual = reference(case_id[:2],case,scopes[key])
                    if expected is None:
                        self.assertIsNone(actual)
                    else:
                        self.assertIsNotNone(actual)
                        self.assertTrue(isclose(actual,expected,abs_tol=1e-9),f"{actual} vs {expected}")


if __name__ == "__main__":
    unittest.main()
