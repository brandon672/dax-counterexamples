"""Exercise the organizer commands using temporary workspaces and archived native outputs."""
from copy import deepcopy
import csv
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

if not __package__:
    import _checkout

from daxlab import read_json
from experiment import ROOT
from ledger_model import lock
from pilot_intake import HEADER
from pilot_score import aggregate


# Launch the regular __main__ entry point in a separate process, including its exit handling.
# Offline commands must never start Power BI, even on a developer's Windows machine.
DRIVER = """
import runpy, sys
from unittest.mock import patch
sys.path.insert(0, "src")
from daxlab import ROOT, input_hash, read_json

def fixture(request):
    archive = read_json(ROOT / "studies/external-pilot/internal-check.json")
    assert request == archive["request"]
    assert input_hash(request) == archive["native"]["input_sha256"]
    return archive["native"]

def offline(request):
    raise AssertionError("An offline command attempted to start the native engine.")

engine = fixture if sys.argv.pop(1) == "archived-native" else offline
with patch("daxlab.run_engine", side_effect=engine) as raw, patch("pilot_score.run_engine", side_effect=engine) as score:
    sys.argv.insert(1, "pilot")
    runpy.run_path(str(ROOT / "lab.py"), run_name="__main__")
    if engine is fixture:
        assert raw.call_count + score.call_count == 1
"""


def tree_files(directory):
    return {p.relative_to(directory): p.read_bytes() for p in directory.rglob("*") if p.is_file()}


class PilotCliTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.workspace = self.home / "private workspace"

    def cli(self, *args, ok=True, archived_native=False):
        mode = "archived-native" if archived_native else "offline"
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", DRIVER, mode, *map(str, args)],
                                cwd=ROOT, capture_output=True, encoding="utf-8", timeout=60)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertNotIn("Traceback (most recent call last)", result.stderr)
        return result

    def test_empty_real_intake_replays_as_zero_without_starting_an_engine(self):
        self.cli("init", "--out", self.workspace)
        original = self.home / "empty"
        self.cli("run", self.workspace, "--out", original)
        ev = read_json(original / "evaluation.json")
        self.assertNotEqual(ev["mode"], "calibration")
        self.assertEqual(ev["authors"], [])
        self.assertEqual(ev["intake"]["rows"], [])
        self.assertEqual(list((original / "records").glob("*.json")), [])
        self.assertTrue((original / "inputs/INTAKE.csv").is_file())
        self.assertTrue((original / "manifest.json").is_file())
        rebuilt = self.home / "again"
        self.cli("replay", original, "--out", rebuilt)
        self.assertEqual(ev, read_json(rebuilt / "evaluation.json"))

    def test_receive_is_idempotent_and_rejects_an_unknown_revision(self):
        self.cli("init", "--out", self.workspace)
        source = ROOT / "examples/ledgers/receipts/lock.json"
        revision = read_json(source)["history"][-1]["digest"]
        self.cli("receive", source, "--workspace", self.workspace)
        snapshot = tree_files(self.workspace)
        self.assertEqual(read_json(self.workspace / "locks" / (revision + ".json")), read_json(source))
        self.cli("receive", source, "--workspace", self.workspace, "--version", revision)
        self.assertEqual(tree_files(self.workspace), snapshot)
        self.cli("receive", source, "--workspace", self.workspace, "--version", "0" * 64, ok=False)
        self.assertEqual(tree_files(self.workspace), snapshot)

    def test_calibration_rebuilt_from_sources_without_old_scores_or_html(self):
        archive = self.home / "calibration"
        self.cli("calibrate", "--out", archive)
        ev = read_json(archive / "evaluation.json")
        self.assertEqual(ev["mode"], "calibration")
        self.assertEqual({a["group"] for a in ev["authors"]}, {"internal"})
        stats = aggregate([ledger for a in ev["authors"] for ledger in a["ledgers"]])
        self.assertEqual([(stats[a]["pass"], stats[a]["eligible"]) for a in ("original", "all_zero", "guarded")],
                         [(4, 8), (4, 8), (5, 8)])
        html = (archive / "report.html").read_bytes()
        live = self.home / "explicit-engine-request"
        self.cli("calibrate", "--out", live, "--live", archived_native=True)
        self.assertEqual(ev, read_json(live / "evaluation.json"))
        (archive / "report.html").unlink()
        (archive / "evaluation.json").unlink()
        rebuilt = self.home / "from-primary-evidence"
        self.cli("replay", archive, "--out", rebuilt)
        self.assertEqual(ev, read_json(rebuilt / "evaluation.json"))
        self.assertEqual(html, (rebuilt / "report.html").read_bytes())

    def registered_archive(self, followup_reason=None):
        self.cli("init", "--out", self.workspace)
        rows = []
        for task, name in (("05", "receipts"), ("07", "margin")):
            source = ROOT / "examples/ledgers" / name / "lock.json"
            envelope = read_json(source)
            root, last = envelope["history"][0]["digest"], envelope["history"][-1]["digest"]
            later = ""
            if task == "05" and followup_reason:
                draft = deepcopy(envelope["history"][-1]["draft"])
                draft["scopes"][0]["expect"]["reason"] = followup_reason
                revised = lock(draft, envelope)
                later = revised["history"][-1]["digest"]
                source = self.home / "revised.json"
                source.write_text(json.dumps(revised), encoding="utf-8")
            self.cli("receive", source, "--workspace", self.workspace, "--version", last)
            rows.append(dict(zip(HEADER, ["fixture", task, "2026-12-01T04:30:00Z", root, last,
                                          "tool", "否", "是", "否", "本人填写", "是", "否", "否", "", later])))
        with (self.workspace / "INTAKE.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, HEADER)
            writer.writeheader()
            writer.writerows(rows)
        archive = self.home / "received"
        self.cli("run", self.workspace, "--out", archive, archived_native=True)
        return archive

    def test_receive_an_older_revision_keeps_later_explanation_out_of_frozen_scores(self):
        reason = "Follow-up recorded after initial scoring"
        archive = self.registered_archive(followup_reason=reason)
        ev = read_json(archive / "evaluation.json")
        row = next(r for r in ev["intake"]["rows"] if r["task"] == "05")
        ledger = next(ledger for a in ev["authors"] for ledger in a["ledgers"] if ledger["task"] == "05")
        self.assertEqual(ledger["digest"], row["digest"])
        self.assertNotEqual(ledger["cells"][0]["expect"]["reason"], reason)
        followup, = ledger["followups"]
        self.assertEqual([followup["digest"]], row["registered_later_digests"])
        self.assertEqual(followup["scopes"][0]["after"]["expect"]["reason"], reason)
        self.assertIn(reason, (archive / "report.html").read_text(encoding="utf-8"))
        self.workspace.rename(self.home / "original-workspace-moved")
        rebuilt = self.home / "replayed-with-followup"
        self.cli("replay", archive, "--out", rebuilt)
        self.assertEqual(ev, read_json(rebuilt / "evaluation.json"))

    def test_received_archive_checks_register_locks_and_native_rows_before_replay(self):
        archive = self.registered_archive()
        ev = read_json(archive / "evaluation.json")
        self.assertNotEqual(ev["mode"], "calibration")
        self.assertEqual([r["group"] for r in ev["intake"]["rows"]], ["internal", "internal"])
        self.assertEqual(sum(len(a["ledgers"]) for a in ev["authors"]), 2)
        native_file, = (archive / "records").glob("*.json")
        locks = list((archive / "inputs/locks").glob("*.json"))
        self.assertTrue(locks)
        registry = archive / "inputs/INTAKE.csv"
        self.workspace.rename(self.home / "original-workspace-moved")
        self.cli("replay", archive, "--out", self.home / "detached")
        self.assertEqual(ev, read_json(self.home / "detached/evaluation.json"))

        altered = read_json(native_file)
        altered["result"]["cells"][0]["value"] = 67890123
        changed_registry = registry.read_text(encoding="utf-8-sig").replace("04:30:00Z", "04:31:00Z")
        for label, file, replacement in (("missing-record", native_file, None),
                                         ("edited-value", native_file, json.dumps(altered).encode()),
                                         ("missing-lock", locks[0], None),
                                         ("edited-intake", registry, changed_registry.encode("utf-8"))):
            with self.subTest(label=label):
                previous = file.read_bytes()
                if replacement is None:
                    file.unlink()
                else:
                    self.assertNotEqual(previous, replacement)
                    file.write_bytes(replacement)
                failed = self.home / label
                before = set(self.home.iterdir())
                self.cli("replay", archive, "--out", failed, ok=False)
                self.assertEqual(set(self.home.iterdir()), before)
                file.write_bytes(previous)

    def test_existing_output_and_failed_run_leave_no_partial_result(self):
        self.cli("init", "--out", self.workspace)
        existing = self.home / "already-there"
        existing.mkdir()
        (existing / "user-file.txt").write_bytes(b"original contents")
        initial = tree_files(existing)
        self.cli("run", self.workspace, "--out", existing, ok=False)
        self.assertEqual(tree_files(existing), initial)
        with (self.workspace / "INTAKE.csv").open("a", encoding="utf-8") as stream:
            stream.write("incomplete,row\n")
        before = set(self.home.iterdir())
        self.cli("run", self.workspace, "--out", self.home / "failed", ok=False)
        self.assertEqual(set(self.home.iterdir()), before)
