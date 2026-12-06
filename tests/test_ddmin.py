"""Search and replay checks for black-box, possibly nonmonotone row predicates."""

from copy import deepcopy
import json
import unittest

if not __package__:
    import _checkout

from ddmin import reduce_rows, replay_rows


def evaluator(predicate):
    def batch(subsets):
        return [{"matches": predicate(tuple(rows)), "observed_rows": len(rows)} for rows in subsets]
    return batch


class DeltaDebuggingTests(unittest.TestCase):
    def test_partitions_complements_cache_and_single_deletion_certificate(self):
        baseline = list("abcdefgh")
        required = set("aeh")
        checked = []

        def batch(subsets):
            for rows in subsets:
                self.assertNotIn(rows, checked)
                checked.append(rows)
            return evaluator(lambda rows: required.issubset(rows))(subsets)

        out = reduce_rows(baseline, batch)
        self.assertEqual(out["minimal"], list("aeh"))
        self.assertTrue(any(r["phase"] == "complement" and r["accepted"] is not None for r in out["rounds"]))
        self.assertEqual(out["metrics"]["unique_evaluations"], len(checked))
        self.assertGreater(out["metrics"]["cache_hits"], 0)
        for i, check in enumerate(out["certificate"]):
            self.assertEqual(check["removed"], out["minimal"][i])
            self.assertEqual(check["remaining"], out["minimal"][:i] + out["minimal"][i + 1:])
            receipt = out["evaluations"][check["evaluation"]]
            self.assertEqual(receipt["remaining"], check["remaining"])
            self.assertFalse(check["matches"])
            self.assertFalse(receipt["verdict"]["matches"])
        self.assertTrue(replay_rows(json.loads(json.dumps(out))))

    def test_sequential_revisits_earlier_rows_after_context_changes(self):
        allowed = {tuple("abcd"), tuple("abd"), tuple("bd")}
        out = reduce_rows("abcd", evaluator(allowed.__contains__), method="linear")
        self.assertEqual(out["minimal"], list("bd"))
        self.assertTrue(all(not c["matches"] for c in out["certificate"]))
        self.assertTrue(replay_rows(out))

    def test_empty_and_single_row_cases(self):
        for method in ("linear", "ddmin"):
            self.assertEqual(reduce_rows([1], evaluator(lambda _: True), method=method)["minimal"], [])
            self.assertEqual(reduce_rows([], evaluator(lambda _: True), method=method)["certificate"], [])
            singleton = reduce_rows([1], evaluator(bool), method=method)
            self.assertEqual(singleton["minimal"], [1])
            self.assertEqual(singleton["certificate"][0]["remaining"], [])

    def test_invalid_verdicts_and_backend_failures_propagate(self):
        for callback in (lambda _: [], lambda _: [{"matches": 1}], lambda _: [{"matches": False}]):
            with self.assertRaises(ValueError):
                reduce_rows([1], callback)
        with self.assertRaisesRegex(RuntimeError, "engine"):
            reduce_rows([1], lambda _: self.fail_engine())
        with self.assertRaises(ValueError):
            reduce_rows([1, 1], evaluator(bool))

    @staticmethod
    def fail_engine():
        raise RuntimeError("engine disconnected")

    def test_replay_rejects_changed_trace_receipt_or_certificate(self):
        original = reduce_rows([3, 8, 9], evaluator(lambda rows: 8 in rows))
        mutants = [deepcopy(original) for _ in range(4)]
        mutants[0]["certificate"][0]["remaining"] = [9]
        mutants[1]["rounds"][1]["candidates"][0]["cached"] = True
        mutants[2]["evaluations"][0]["verdict"]["matches"] = False
        mutants[3]["metrics"]["batch_seconds"] = [-1] * mutants[3]["metrics"]["evaluator_batches"]
        for record in mutants:
            with self.assertRaises(ValueError):
                replay_rows(record)
