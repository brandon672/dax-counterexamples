"""Publication checks for the frozen, answer-independent v1.2 transfer fixtures."""
import math
import os
import unittest

if not __package__:
    import _checkout

from bench_data import reference
from daxlab import input_hash, run_engine
from experiment import dataset, index_recording, request_for
from feedback_transfer import transfer_cases


FROZEN_SHA256 = "26ae5deb5c0bc64d0d7ea35add281cf90a7d50a0b753d17ae0cc52ee17012d0d"

# Explicit calculations from the new transaction ledgers, before native execution.
ANCHORS = {
    "01": {"all": 4, "store-A": 1, "store-B": 2, "store-C": 3},
    "02": {"jan": 1, "feb": 2, "jan-feb": 2, "mar": 1, "apr": 0},
    "03": {"jan": 1, "jan-A": 1, "feb": 2, "feb-A": 1, "feb-B": 2, "jan-feb": 3,
           "mar": 1, "apr": 0},
    "04": {"jan": 12, "feb": 9, "jan-feb": 21, "mar": 20, "apr": 26},
    "05": {"jan": 38, "feb": 30, "jan-feb": 68, "mar": 17, "apr": 0},
    "06": {"before": 0, "jan-end": 52, "feb-end": 55, "gap": 72, "gap-A": 34, "gap-B": 38,
           "mar-end": 74},
    "07": {"jan": 36/120, "jan-A": -12/40, "feb": 10/80, "feb-A": None, "feb-B": 0,
           "jan-feb": 46/200, "mar": None, "apr": 0.5},
    "08": {"jan": 6/48, "feb": 37/60, "jan-feb": 31/12, "mar": None, "apr": 0},
    "09": {"jan": 100*(14/120 - 41/100), "jan-A": 50, "jan-B": -50,
           "feb": 100*(30/50 - 14/120), "mar": None, "apr": None},
    "10": {"jan": 6, "feb": 10, "jan-feb": 16, "mar": 6, "apr": 0},
    "11": {"jan": 2/3, "feb": 1/2, "jan-feb": 3/5, "mar": 0, "apr": None},
    "12": {"jan-30": None, "jan-31": 1, "jan-feb1": 1/3, "jan-mar31": 1/3, "feb-mar1": None,
           "feb-mar3": 1, "feb-apr30": 1/2, "mar-apr30": 1},
}


def transaction_hash(case):
    return input_hash({k: v for k, v in case["tables"].items() if k not in {"D", "Cutoff"}})


class TransferFixturesTest(unittest.TestCase):
    def test_frozen_inputs_are_new_and_share_the_public_filter_templates(self):
        cases = transfer_cases()
        self.assertEqual(input_hash(cases), FROZEN_SHA256)
        old = dataset()
        self.assertEqual(set(cases), {task["id"] for task in old})
        for task in old:
            case = cases[task["id"]]
            with self.subTest(task=task["id"]):
                self.assertEqual(case["split"], "transfer")
                self.assertNotIn(case["id"], {c["id"] for c in task["cases"]})
                self.assertNotIn(transaction_hash(case), {transaction_hash(c) for c in task["cases"]})
                self.assertEqual(case["scopes"], task["cases"][0]["scopes"])
                self.assertEqual(set(case["tables"]), set(task["schema"]))
                for link in task["relationships"]:
                    parent = [r[link["toColumn"]] for r in case["tables"][link["toTable"]]]
                    self.assertEqual(len(parent), len(set(parent)))
                    children = {r[link["fromColumn"]] for r in case["tables"][link["fromTable"]]}
                    self.assertLessEqual(children, set(parent))

    def test_hand_calculations(self):
        cases = transfer_cases()
        for key, anchors in ANCHORS.items():
            case = cases[key]
            scopes = {s["id"]: s for s in case["scopes"]}
            self.assertEqual(set(anchors), set(scopes))
            for scope_id, expected in anchors.items():
                with self.subTest(task=key, scope=scope_id):
                    actual = reference(key, case, scopes[scope_id])
                    if expected is None:
                        self.assertIsNone(actual)
                    else:
                        self.assertIsNotNone(actual)
                        self.assertTrue(math.isclose(expected, actual, rel_tol=1e-10, abs_tol=1e-10))

    @unittest.skipUnless(os.name == "nt" and os.environ.get("DAXLAB_TEST_NATIVE") == "1",
                         "requires Windows Power BI Desktop and DAXLAB_TEST_NATIVE=1")
    def test_every_transfer_reference_matches_real_tabular(self):
        cases = transfer_cases()
        tasks = dataset()
        for task in tasks:
            task["cases"] = [cases[task["id"]]]
        req = request_for(tasks, [], {"transfer"})
        values, errors = index_recording(req, run_engine(req))
        self.assertFalse(errors)
        for key, case in cases.items():
            for scope in case["scopes"]:
                actual = values["gold-"+key, case["id"], scope["id"]]
                expected = reference(key, case, scope)
                with self.subTest(task=key, scope=scope["id"]):
                    if expected is None:
                        self.assertIsNone(actual)
                    else:
                        self.assertIsNotNone(actual)
                        self.assertTrue(math.isclose(expected, actual, rel_tol=1e-8, abs_tol=1e-8))
