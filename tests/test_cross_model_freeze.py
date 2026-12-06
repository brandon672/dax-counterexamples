"""Regression checks for the locked paired screens, oracle evidence and API boundary."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

DIRECTORY = Path(__file__).resolve().parents[1] / "studies" / "cross-model"


def study_command(*args):
    return subprocess.check_output([sys.executable, *args], cwd=DIRECTORY, text=True, encoding="utf-8")


class CrossModelFreezeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.freeze = json.loads((DIRECTORY / "freeze.json").read_text(encoding="utf-8"))

    def test_native_groups_and_control_gate(self):
        self.assertIn("270 native/Python comparisons", study_command("study.py", "replay"))
        policy = self.freeze["policy"]
        self.assertEqual(policy["detail_screen"], list(range(6)))
        self.assertEqual(policy["mixed_screen"], [0, 2, 4, 6, 7, 8])
        for info in self.freeze["paired_controls"].values():
            self.assertTrue(info["hidden_wrong"])
            self.assertTrue(info["executable"])
        self.assertTrue(self.freeze["paired_controls"]["09"]["detail_screen"])
        self.assertFalse(self.freeze["paired_controls"]["09"]["mixed_screen"])

    def test_offline_requests_use_only_public_inputs(self):
        result = json.loads(study_command("generate.py", "dry-run"))
        self.assertEqual(result["calls_sent"], 0)
        self.assertEqual([r["count"] for r in result["requests"].values()], [10] * 4)
        for t in self.freeze["tasks"]:
            prompt = self.freeze["prompts"][t["id"]]
            self.assertIn(t["prompt"], prompt)
            for private in [t["control"], t["reference"], t["control_fault"],
                            *(e for ledger in t["ledgers"] for e in ledger["entities"])]:
                self.assertNotIn(private, prompt)

    def test_native_rollup_and_missing_evidence_are_rejected(self):
        # Run in the study's import context, separately from the project's other study.py.
        study_command("-c", """
import copy
import study
tasks, archive = study.verified_inputs()
t = tasks[0]
l = t['ledgers'][0]
raw = archive['records'][t['id']][l['id']]
for field, value in [('ScopeValue', -1), ('DateMembers', ''), ('ReferenceValue', 117774)]:
    changed = copy.deepcopy(raw)
    changed['result']['axes']['dimension']['matrix']['rows'][0][field] = value
    try:
        study.score(t, l, t['control'], changed)
    except ValueError:
        continue
    raise AssertionError(field)
states = {s: ['pass'] * 9 for s in study.SPLITS}
states['holdout-a'][8] = 'wrong'
assert study.paired_result(states)['hidden_wrong'] is True
states['holdout-b'][0] = 'error'
assert study.paired_result(states)['hidden_wrong'] is None
""")
