"""Verify the screened transaction examples sent to the commercial repair arms."""
from copy import deepcopy
import json
import unittest
from zipfile import ZipFile

if not __package__:
    import _checkout

from studies.repair import witness


class RepairWitnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.feedback = json.loads(witness.FEEDBACK.read_bytes())
        with ZipFile(witness.RECORDING) as archive:
            cls.cases = json.loads(archive.read("traces.json"))

    def test_offline_replay_recovers_only_original_screen_rows(self):
        self.assertEqual(witness.replay(self.cases, self.feedback), self.feedback)
        for key, task, screen, _, _ in witness.inputs():
            with self.subTest(key=key):
                self.assertNotIn("ledgers", task)
                self.assertEqual(screen["id"], "screen")
                example = self.feedback[key]
                self.assertEqual(set(example), {"coordinate", "rows"})
                table, = example["rows"]
                for row in example["rows"][table]:
                    self.assertIn(row, screen["tables"][table])

    def test_screen_returning_buyer_witness_requires_all_three_facts(self):
        key = "openai-4.1-mini-16384/07"
        trace = self.cases[key]["trace"]
        self.assertEqual(trace["minimal"], [1, 4, 5])
        self.assertEqual({r["Store"] for r in self.feedback[key]["rows"]["Sales"]}, {"Elm", "Ash"})
        preserved = next(trial["verdict"] for trial in trace["evaluations"]
                         if trial["remaining"] == trace["minimal"])
        self.assertEqual((preserved["matches"], preserved["expected"], preserved["actual"]), (True, 1, 0))
        reasons = {item["removed"]: trace["evaluations"][item["evaluation"]]["verdict"]["reason"]
                   for item in trace["certificate"]}
        self.assertEqual(reasons, {
            1: "target_now_correct",
            4: "fewer_than_two_in_period_stores",
            5: "fewer_than_two_in_period_stores",
        })

    def test_injected_transaction_in_published_feedback_fails_replay(self):
        feedback = deepcopy(self.feedback)
        feedback["openai-4.1-mini-16384/07"]["rows"]["Sales"][0]["Buyer"] = "foreign-row"
        with self.assertRaisesRegex(ValueError, "feedback differs"):
            witness.replay(self.cases, feedback)

    def test_blank_is_distinct_from_zero_and_native_reference_is_checked(self):
        key = "openai-4.1-16384/03"
        traces = deepcopy(self.cases)
        case = traces[key]
        minimal = next(trial["verdict"] for trial in case["trace"]["evaluations"]
                       if trial["remaining"] == case["trace"]["minimal"])
        self.assertEqual((minimal["expected"], minimal["actual"]), (0, None))
        matrix = case["native"][minimal["native_request_sha256"]]["result"]["axes"]["dimension"]["matrix"]
        cell = next(row for row in matrix["rows"]
                    if (row["EntityKey"], row["DayKey"]) == ("Alder", "2024-02-02"))
        cell["ReferenceValue"] = None
        with self.assertRaisesRegex(ValueError, "Python/native disagreement"):
            witness.replay(traces, self.feedback)
