"""Checks for paired denominators, exact feedback text and error-versus-BLANK evidence."""
import unittest

if not __package__:
    import _checkout

from feedback_report import TARGETED_ARM, build_report


def result(parent, arm, localized, executes, correct, feedback, actual=None):
    state = "pass" if correct else ("mismatch" if executes else "error")
    return {
        "parent": parent, "task": "02", "model": parent, "arm": arm,
        "localized": localized, "execution_pass": executes, "heldout_pass": correct,
        "development_pass": correct, "transfer_pass": correct, "extracted": True,
        "feedback": feedback,
        "checks": [{"case": "02-new", "scope": "feb", "split": "transfer",
                    "state": state, "actual": actual, "expected": 0}],
    }


class FeedbackReportTests(unittest.TestCase):
    def rows(self):
        first = result("a", "generic", True, False, False, "通知")
        second = result("b", "generic", False, True, True, "通知", actual=0)
        return [first, result("a", "located", True, True, False, "检查日期表"),
                result("a", TARGETED_ARM, True, True, True, "测试用提醒\n再核对一次", actual=0),
                second, dict(second, arm="located")]

    def test_paired_counts_and_fallback_denominator(self):
        report = build_report(self.rows())
        self.assertIn("| All · Generic | 2 | 1 | 1 | 1 | 1 |", report)
        self.assertIn("| Matched · Rule-based | 1 | 1 | 0 | 0 | 0 |", report)
        self.assertIn("| Unmatched · Rule-based | 1 | 1 | 1 | 1 | 1 |", report)
        self.assertIn("| All | Execution | 1 | 0 | 1 | 0 |", report)
        self.assertIn("| All | Held-out | 0 | 0 | 1 | 1 |", report)
        self.assertIn("| 02 | a | Task-specific | Pass | Pass | Pass | Pass |", report)
        self.assertNotIn("| 02 | b |", report)

    def test_feedback_and_execution_failure_have_precise_attribution(self):
        report = build_report(self.rows())
        self.assertIn("测试用提醒\n再核对一次", report)
        self.assertIn("Generic · execution failed", report)
        self.assertIn("Rule-based · returned BLANK (mismatch)", report)
        self.assertIn("Task-specific · returned 0 (match)", report)
        self.assertEqual(report, build_report(reversed(self.rows())))

    def test_incomplete_duplicate_and_different_fallback_are_rejected(self):
        rows = self.rows()
        for broken in (rows[1:], rows + rows[:1], rows[:-1] + [dict(rows[-1], execution_pass=False)]):
            with self.assertRaises(ValueError):
                build_report(broken)

    def test_subsets_without_targeted_feedback(self):
        rows = self.rows()[3:]
        report = build_report(rows)
        self.assertIn("| Matched · Rule-based | 0 | — |", report)
        self.assertIn("No drafts received a task-specific hint", report)
