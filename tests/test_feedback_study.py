"""Regression coverage for enrollment, identical fallback and the raw-evidence replay."""
import tempfile
from pathlib import Path
import unittest

if not __package__:
    import _checkout

from daxlab import read_json
from experiment import ARTIFACTS
from feedback_report import TARGETED_ARM
from feedback_study import ARCHIVE, TARGETED_PARENTS, freeze, inputs, scored


class FeedbackStudyTest(unittest.TestCase):
    def test_shared_controls_and_original_prompts(self):
        _, plan = inputs()
        jobs = {j["id"]: j for j in plan["jobs"]}
        old = {j["parent"]:j for j in read_json(ARTIFACTS / "repairs-jobs.json") if j["arm"] == "compiler"}
        arms = {(a["parent"], a["arm"]): a for a in plan["arms"]}
        self.assertEqual(len(old), 16)
        self.assertEqual({p for p, arm in arms if arm == TARGETED_ARM}, TARGETED_PARENTS)
        self.assertEqual(len(arms), 34)
        self.assertEqual(len(jobs), 23)
        for parent, original in old.items():
            control, located = arms[parent, "generic"], arms[parent, "located"]
            self.assertEqual(jobs[control["generation_id"]]["prompt"], original["prompt"])
            self.assertEqual(located["shared_control"], not located["localized"])
            self.assertEqual(control["generation_id"] == located["generation_id"], located["shared_control"])
            for arm in (located, arms.get((parent, TARGETED_ARM))):
                if arm:
                    expected = original["prompt"].replace(original["feedback"], arm["feedback"])
                    self.assertEqual(jobs[arm["generation_id"]]["prompt"], expected)
        self.assertTrue(all(j["id"].startswith(("generic-", "located-", TARGETED_ARM + "-")) for j in jobs.values()))

    def test_conflicting_plan_cannot_reuse_the_recording_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "plan.json").write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "different"):
                freeze(path)
            self.assertEqual((path / "plan.json").read_text(), "{}")

    def test_replay_recovers_execution_and_transfer_from_cells(self):
        rows = scored(ARCHIVE)
        self.assertEqual(len({r["generation_id"] for r in rows}), 23)
        for row in rows:
            checks = row["checks"]
            self.assertEqual(row["execution_pass"], all(c["state"] != "error" for c in checks))
            transfer = [c for c in checks if c["split"] == "transfer"]
            self.assertTrue(transfer)
            self.assertEqual(row["transfer_pass"], all(c["state"] == "pass" for c in transfer))
