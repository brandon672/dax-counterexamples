"""Check frozen v1.3 challenge ledgers against hand calculations and native DAX."""
import os
import unittest

if not __package__:
    import _checkout

from bench_data import reference
from blank_challenge import challenge_cases
from daxlab import input_hash, run_engine
from experiment import dataset, equal, index_recording, request_for
from feedback_transfer import transfer_cases


FROZEN_SHA256 = "2f347fb7cb3ee75ceba58f26e8e033bfd210fa7e200b0018b56f43386a3bb548"
MONTHS = ("may", "june", "may-and-july")
STORES = ("may-east", "may-company", "june-west", "june-company")
AS_OF = ("may-asof-may30", "may-asof-may31", "may-asof-jun02", "jun-asof-jul01", "jun-asof-jul02")

# These are the two expected cell vectors, calculated from the source transactions.
ANCHORS = {
    "01": (("company", "east", "west"), (1, 1, 0), (3, 2, 2)),
    "02": (MONTHS, (0, 1, 0), (1, 2, 2)),
    "03": (STORES, (0, 0, 0, 0), (1, 2, 1, 1)),
    "04": (MONTHS, (0, 0, 26 + 21), (12 + 9, 31 + 4, 12 + 9 + 40)),
    "05": (MONTHS, (0, 0, 0), (10 + 50, 35 + 10, 10 + 50 + 13)),
    "06": (("may-12", "two-days", "two-days-east", "two-days-west"),
           (0, 0, 0, 0), (4 + 8, 4 + 8 + 12 + 18 + 3, 8 + 12 + 3, 4 + 18)),
    "07": (STORES, (None, None, None, None), (0, 40 / 100, -20 / 40, 0)),
    "08": (MONTHS, (None, None, None), (0, -28 / -40, 10 / 40)),
    "09": (STORES, (None, None, None, None), (0, 70 - 45, 0, 40 - 70)),
    "10": (MONTHS, (0, 0, 0), (14 + 8, 11, 14 + 8 + 19)),
    "11": (MONTHS, (None, None, None), (1 / 3, 0, 2 / 4)),
    "12": (AS_OF, (None, None, None, None, None), (None, 1, 1 / 3, 0, 1 / 2)),
}


def transaction_hash(case):
    return input_hash({k: v for k, v in case["tables"].items() if k not in {"D", "Cutoff"}})


class BlankChallengeTest(unittest.TestCase):
    def test_frozen_new_transactions_filters_and_schema(self):
        cases = challenge_cases()
        self.assertEqual(input_hash(cases), FROZEN_SHA256)
        tasks = dataset()
        prior_transfer = transfer_cases()
        self.assertEqual(set(cases), {task["id"] for task in tasks})
        for task in tasks:
            key = task["id"]
            old = [*task["cases"], prior_transfer[key]]
            old_hashes = {transaction_hash(c) for c in old}
            old_filters = {input_hash(s["filters"]) for c in old for s in c["scopes"]}
            with self.subTest(task=key):
                self.assertEqual([c["id"] for c in cases[key]], [f"{key}-v13-edge", f"{key}-v13-mixed"])
                self.assertTrue({c["id"] for c in cases[key]}.isdisjoint(c["id"] for c in old))
                hashes = {transaction_hash(c) for c in cases[key]}
                self.assertEqual(len(hashes), 2)
                self.assertTrue(hashes.isdisjoint(old_hashes))
            for case in cases[key]:
                with self.subTest(case=case["id"]):
                    self.assertEqual(case["split"], "challenge")
                    self.assertEqual(set(case["tables"]), set(task["schema"]))
                    scopes = case["scopes"]
                    self.assertEqual(len({s["id"] for s in scopes}), len(scopes))
                    filters = {input_hash(s["filters"]) for s in scopes}
                    self.assertEqual(len(filters), len(scopes))
                    # The unfiltered company total in task 01 is the sole shared selection.
                    self.assertEqual(filters & old_filters, {input_hash([])} if key == "01" else set())
                    for table, rows in case["tables"].items():
                        schema = task["schema"][table]
                        primary = next(iter(schema))
                        self.assertEqual(len(rows), len({row[primary] for row in rows}))
                        for row in rows:
                            self.assertEqual(set(row), set(schema))
                    for link in task["relationships"]:
                        left = {r[link["fromColumn"]] for r in case["tables"][link["fromTable"]]}
                        right = {r[link["toColumn"]] for r in case["tables"][link["toTable"]]}
                        self.assertLessEqual(left, right)
                    for scope in scopes:
                        for f in scope["filters"]:
                            table, column = f["table"], f["column"]
                            self.assertIn(column, task["schema"][table])
                            if table in {"D", "Cutoff"}:
                                self.assertLessEqual(set(f["values"]), {r[column] for r in case["tables"][table]})

    def test_all_hand_calculations(self):
        cases = challenge_cases()
        self.assertEqual(set(cases), set(ANCHORS))
        for key, (scopes, edge, mixed) in ANCHORS.items():
            for case, expected in zip(cases[key], (edge, mixed), strict=True):
                self.assertEqual(tuple(s["id"] for s in case["scopes"]), scopes)
                for scope, wanted in zip(case["scopes"], expected, strict=True):
                    with self.subTest(case=case["id"], scope=scope["id"]):
                        actual = reference(key, case, scope)
                        self.assertTrue(equal(wanted, actual), f"expected {wanted!r}, got {actual!r}")

    @unittest.skipUnless(os.name == "nt" and os.environ.get("DAXLAB_TEST_NATIVE") == "1",
                         "requires Windows Power BI Desktop and DAXLAB_TEST_NATIVE=1")
    def test_every_challenge_reference_matches_real_tabular(self):
        cases = challenge_cases()
        tasks = dataset()
        for task in tasks:
            task["cases"] = cases[task["id"]]
        req = request_for(tasks, [], {"challenge"})
        values, errors = index_recording(req, run_engine(req))
        self.assertFalse(errors)
        self.assertEqual(len(values), 84)
        for key, ledgers in cases.items():
            for case in ledgers:
                for scope in case["scopes"]:
                    with self.subTest(case=case["id"], scope=scope["id"]):
                        expected = reference(key, case, scope)
                        actual = values["gold-" + key, case["id"], scope["id"]]
                        self.assertTrue(equal(expected, actual), f"expected {expected!r}, got {actual!r}")
