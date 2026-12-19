"""Run the command, scheduler, contracts and reduction with a mock Tabular transport."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

import context_native as native
from daxlab import input_hash
import probe


def fake_native(request):
    """Emulate only constants and COUNTROWS(Sales) on generated sales fixtures."""
    if request["reference"] is not None or "StudyReference" in str(request["queries"]):
        raise AssertionError("The custom path installed a reference")
    tid = request["task"]["id"].removeprefix("context-")
    rows = []
    for ctx in request["context_diagnostics"]:
        query = ctx["isolated"]
        side = re.search(r'ROW\("PairSide", "(\w+)"', query).group(1)
        entities, days = [re.findall(r'"([^"]+)"', text) for text in re.findall(r'TREATAS\(\{([^}]+)', query)]
        view = {**request["case"], side: {"entities": entities, "dates": days}}
        ids = sorted(r["LineID"] for r in native.visible_rows(tid, view, side))
        expression = request["formula"]
        result = (len(ids) or None) if expression == "COUNTROWS(Sales)" else int(expression)
        rows.append({"PairSide": side, "ScopeValue": 0, "EntityMembers": "|".join(sorted(entities)),
                     "DateMembers": ",".join(sorted(days)), "RowIDs": ",".join(map(str, ids)),
                     "CandidateValue": result, "CandidateError": False})
    axis = {"matrix": {"rows": rows, "errors": []}, "scalar": {"rows": [], "errors": []}}
    return {"input_sha256": input_hash(request), "result": {
        "engine": native.ENGINE, "version": "fixture", "definition_error": None, "axes": {"dimension": axis}}}


class CustomProbeTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "local.dax"
        self.bundle = self.path.with_suffix(".zip")
        deny = AssertionError("A custom run used the business oracle")
        self.enterContext(patch.object(native, "_reference", side_effect=deny))
        self.enterContext(patch.object(native, "expected_value", side_effect=deny))
        self.native = self.enterContext(patch("minimize_native.NativeSession"))
        self.native.return_value.__enter__.return_value.evaluate.side_effect = fake_native

    def command(self, *args):
        stream = StringIO()
        with patch.object(sys, "argv", ["lab.py probe", "search", *map(str, args)]), \
                redirect_stdout(stream), redirect_stderr(stream):
            probe.main()
        return stream.getvalue()

    def search(self, tid, formula, *args):
        self.path.write_text(formula, encoding="utf-8-sig")
        return self.command("--task", tid, "--formula", self.path, "--out", self.bundle, *args)

    def replay(self):
        self.native.side_effect = AssertionError("Offline replay started a native session")
        return self.command("--replay-custom", self.bundle)

    def test_direct_entry_preserves_the_search_subcommand(self):
        self.path.write_text("-1", encoding="utf-8")
        with patch.object(sys, "argv", ["lab.py probe", "--task", "03", "--formula", str(self.path),
                                        "--budget", "1", "--bounded", "1", "--out", str(self.bundle)]), \
                redirect_stdout(StringIO()):
            probe.main()
        self.assertIn("1-minimal", self.replay())

    def test_triads_are_minimized_before_replay_and_tampering_is_rejected(self):
        text = self.search("07", "-1", "--strategy", "round_robin", "--budget", 3, "--bounded")
        self.native.assert_called_once()
        self.assertIn("1-minimal counterexample for non_negative_subadditivity", text)
        self.assertIn("UNION", text)
        self.assertIn("nonnegative integers", text)
        data = probe._read_zip(self.bundle)
        self.assertIsNone(data["scope"])
        self.assertTrue(data["reduction"]["trace"]["one_minimal"])
        self.assertIn("1-minimal", self.replay())
        data["reduction"]["trace"]["certificate"][0]["matches"] = True
        with self.assertRaisesRegex(ValueError, "certificate changed"):
            probe._verify_custom(data)

    def test_physical_edit_shows_both_states_and_real_filter_selections(self):
        text = self.search("07", "COUNTROWS(Sales)", "--strategy", "round_robin", "--budget", 6)
        self.assertIn("Sales (left)", text)
        self.assertIn("Sales (right)", text)
        self.assertIn("LineID", text)
        self.assertIn("LEFT", text)
        self.assertIn("RIGHT", text)
        self.assertIn("duplicate_buyer_invariance", self.replay())

    def test_default_adaptive_miss_checks_canonical_representatives_only(self):
        text = self.search("07", "0", "--budget", 1, "--bounded")
        data = probe._read_zip(self.bundle)
        self.assertEqual(data["plan"]["strategy"], "adaptive")
        self.assertEqual(data["plan"]["bounded"], 2)
        self.assertFalse(data["scope"]["certificate"]["calibrated"])
        self.assertIn("canonical representatives only", text)
        self.assertIn("Bounded verified", self.replay())
        self.native.assert_called_once()

    def test_bounded_witness_enters_the_same_reducer(self):
        text = self.search("03", "-1", "--strategy", "round_robin", "--budget", 1, "--bounded", 1)
        self.assertIn("Bounded violation", text)
        self.assertIn("1-minimal", self.replay())
        self.native.assert_called_once()

    def test_invalid_scope_and_existing_archive_fail_before_engine_start(self):
        with self.assertRaises(SystemExit):
            self.search("01", "1", "--bounded")
        self.bundle.write_bytes(b"existing")
        with self.assertRaises(SystemExit):
            self.search("03", "1")
        self.assertEqual(self.bundle.read_bytes(), b"existing")
        self.native.assert_not_called()
