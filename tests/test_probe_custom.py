"""Run the command, scheduler, contracts and reduction with a mock Tabular transport."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

import context_native as native
from axiom_study import Receipts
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
        ids = sorted(r["SnapshotID" if tid == "01" else "LineID"] for r in native.visible_rows(tid, view, side))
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
        self.assertEqual(data["format"], "dax-custom-search-v2")
        self.assertEqual(data["plan"]["strategy"], "adaptive")
        self.assertEqual(data["plan"]["bounded"], 2)
        self.assertFalse(data["scope"]["certificate"]["calibrated"])
        self.assertIn("canonical representatives only", text)
        self.assertIn("Bounded verified", self.replay())
        self.native.assert_called_once()

    def test_offline_v1_replay_reconstructs_historical_orders_and_certificates(self):
        # Whole-transcript digests from 014574e with the same fake_native transport.
        archives = (
            ("03", "0", "adaptive", 5, 8, 3, "135780fe555418f91233aad3b3fa21a8b614f1944b96c25b13ea1e6d4653a695"),
            ("07", "0", "static_ast", 9, 16, 3, "45d34e315f5086b87fd5da65722ae9367a75f57d0277e593ebc88abce3b37acf"),
            ("03", "-1", "round_robin", 9, 1, 1, "5235a874346e00971c17eb988cee75c6b8bf7db61a93c2f124735d2de27183c8"),
            ("07", "0", "random", 1, 5, None, "e5a47b0f13721b943b017e98852f3289f1f2a82b2e1f351dc3868aac66f61831"),
        )
        for tid, formula, strategy, seed, budget, bound, digest in archives:
            with self.subTest(strategy=strategy):
                plan = dict(task=tid, expression=formula, strategy=strategy, seed=seed,
                            budget=budget, bounded=bound)
                mock = Receipts(session=SimpleNamespace(evaluate=fake_native))
                data = probe._custom(plan, mock, version="dax-custom-search-v1")
                self.assertEqual(input_hash(data), digest)
                self.bundle = self.path.with_name(strategy + ".zip")
                probe._write_zip(self.bundle, data)
                self.assertIn("search probes", self.replay())
                data["steps"][0]["index"] += 1
                with self.assertRaisesRegex(ValueError, "certificate changed"):
                    probe._verify_custom(data)
        self.native.assert_not_called()

    def test_bounded_witness_enters_the_same_reducer(self):
        # The seeded ring starts with F1 here, so a constant passes the first
        # pair and must be caught by the count partition in the finite check.
        text = self.search("03", "-1", "--strategy", "round_robin", "--seed", 9, "--budget", 1, "--bounded", 1)
        self.assertIn("Bounded violation", text)
        self.assertIn("1-minimal", self.replay())
        self.native.assert_called_once()

    def test_invalid_scope_and_protected_archives_fail_before_engine_start(self):
        with self.assertRaises(SystemExit):
            self.search("02", "1", "--bounded")
        with patch.object(probe, "ROOT", self.path.parent):
            studies = self.path.parent / "studies"
            studies.mkdir()
            self.bundle = self.path.parent / "runs" / ".." / "studies" / "evidence.zip"
            (studies / "evidence.zip").write_bytes(b"existing")
            with self.assertRaises(SystemExit):
                self.search("03", "1")
            self.assertEqual((studies / "evidence.zip").read_bytes(), b"existing")
            self.bundle = self.path.with_suffix(".zip")
            with self.assertRaises(SystemExit):
                self.search("03", "1", "--html", studies / "note.html")
            self.assertFalse((studies / "note.html").exists())
        self.native.assert_not_called()

    def test_definition_replaces_both_outputs_and_escapes_title(self):
        html = self.bundle.with_suffix(".html")
        self.search("03", "0", "--html", html)
        text = self.search("03", "-- note = foo\nDEFINE MEASURE 'Sales'[<Net>] = -1", "--html", html)
        self.assertIn("<Net>", text)
        data = probe._read_zip(self.bundle)
        self.assertEqual(data["plan"]["expression"], "-1")
        self.assertEqual(data["plan"]["measure_name"], "<Net>")
        report = html.read_bytes()
        self.assertIn(b"<title>&lt;Net&gt;", report)
        self.assertNotIn(b"<Net>", report)
        self.command("--replay-custom", self.bundle, "--html", html)
        self.assertEqual(html.read_bytes(), report)

    def test_archive_protection_follows_directory_links(self):
        root = self.path.parent
        safe, alias = root / "studies", root / "exports"
        safe.mkdir()
        with patch.object(probe, "ROOT", root):
            try:
                alias.symlink_to(safe, target_is_directory=True)
            except OSError:
                # Windows may require elevated privileges to create a symlink.
                # Exercise the same resolved target through a relative alias.
                alias = safe / ".." / "studies"
            with self.assertRaisesRegex(ValueError, "protected"):
                probe._save_custom({}, out=alias / "data.zip")
            self.assertEqual(list(safe.iterdir()), [])

    def test_export_failure_preserves_existing_files_and_cleans_staging(self):
        html = self.bundle.with_suffix(".html")
        for path in (html, self.bundle):
            path.write_bytes(b"previous")
        for target in ("probe_report.render", "pathlib.Path.replace", "probe.ZipFile.testzip"):
            with self.subTest(target=target), patch(target, side_effect=OSError("failed")):
                with self.assertRaises(SystemExit):
                    self.search("03", "0", "--html", html, "--budget", 1)
                for path in (self.bundle, html):
                    self.assertEqual(path.read_bytes(), b"previous")
                self.assertEqual(set(self.path.parent.iterdir()), {html, self.bundle, self.path})

    def test_input_collision_and_invalid_suffix_are_rejected(self):
        self.path = self.path.with_suffix(".html")
        for path in (self.path, self.path.with_suffix(".json")):
            with self.assertRaises(SystemExit):
                self.search("03", "1", "--html", path)
        self.assertEqual(self.path.read_text("utf-8-sig"), "1")
        self.native.assert_not_called()

    def test_daily_mean_and_snapshots_can_run_without_a_reference(self):
        for tid, views in (("01", 9), ("04", 21)):
            with self.subTest(task=tid):
                self.bundle = self.path.with_name(tid + ".zip")
                self.assertIn("Bounded verified", self.search(tid, "0", "--budget", 1, "--bounded", 1))
                scope = probe._read_zip(self.bundle)["scope"]
                self.assertEqual(scope["scope"]["selections_per_ledger"], views)
                self.assertFalse(scope["certificate"]["calibrated"])
