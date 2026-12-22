"""The integrated audit must be reproducible with the earlier studies unavailable."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

if not __package__:
    import _checkout

import context_evidence as evidence
import probe


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        deny = AssertionError("Replay attempted a separate study, engine or network connection.")
        with TemporaryDirectory() as tmp, \
                patch("search_study.replay", side_effect=deny), \
                patch("verification_study.replay", side_effect=deny), \
                patch("minimize_native.NativeSession.__enter__", side_effect=deny), \
                patch("socket.socket.connect", side_effect=deny):
            target = Path(tmp) / "derived"
            cls.result = probe.replay(out=target)
            cls.rebuilt = {p.stem: p.read_bytes() for p in target.iterdir()}

    def test_export_is_byte_identical_to_all_tables(self):
        self.assertEqual(set(self.rebuilt), set(evidence.TABLES))
        with ZipFile(evidence.BUNDLE) as z:
            for k, value in self.rebuilt.items():
                self.assertEqual(z.read(f"derived/{k}.json"), value)
            for k in evidence.RUNS:
                raw = json.loads(z.read(f"native/{k}.json"))
                self.assertNotIn("results", raw)
                self.assertNotIn("traces", raw)
                self.assertEqual(len(raw["receipts"]), raw["engine"]["evaluations"])
        self.assertEqual(len(json.loads(self.rebuilt["trajectories"])), 4400)
        self.assertEqual(len(json.loads(self.rebuilt["minimal"])), 18)
        self.assertEqual(len(json.loads(self.rebuilt["bounded"])), 22)

    def test_disjoint_counts_agree_with_per_formula_inventory(self):
        rows = self.result["quadrants"]
        for r, item in zip(rows, self.result["report"]["inventory"], strict=True):
            self.assertEqual([r[k] for k in ("group", "task", "label")],
                             [item[k] for k in ("group", "task", "label")])
            self.assertEqual(sum(r[k] for k in evidence.STATES), item["cases"])
        for group, expected in (("draft", (118, 410, 0, 1872)), ("control", (123, 257, 0, 304)),
                                ("reference", (0, 0, 0, 684))):
            panel = [r for r in rows if r["group"] == group]
            self.assertEqual(tuple(sum(r[k] for r in panel) for k in evidence.STATES), expected)

    def test_rehashed_changed_table_still_fails_and_writes_nothing(self):
        files = evidence._read(evidence.BUNDLE)
        with TemporaryDirectory() as tmp:
            bad, target = Path(tmp) / "untrusted.zip", Path(tmp) / "out"
            files["derived/quadrants.json"] += b"\n"
            with ZipFile(bad, "w") as z:
                for name, body in files.items():
                    z.writestr(name, body)
                z.writestr("manifest.json", evidence._manifest(files))
            with patch.object(evidence, "reconstruct", return_value=self.result) as rebuild:
                with self.assertRaisesRegex(ValueError, "quadrants"):
                    probe.replay(bad, out=target)
                self.assertEqual(set(rebuild.call_args.args[0]), set(evidence.RUNS))
            self.assertFalse(target.exists())

    def test_pin_inventory_and_engine_consistency(self):
        with patch.object(evidence, "DIGEST", "0" * 64), self.assertRaisesRegex(ValueError, "pinned"):
            evidence.replay()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.zip"
            with ZipFile(path, "w") as z:
                z.writestr("manifest.json", b"{}")
            with self.assertRaisesRegex(ValueError, "inventory"):
                probe.replay(path)
        mixed = {k: {"receipts": {"r": {"result": {"version": k}}}} for k in evidence.RUNS}
        with self.assertRaisesRegex(ValueError, "version"):
            evidence.reconstruct(mixed)

    def test_sealing_refuses_existing_files(self):
        with self.assertRaisesRegex(ValueError, "fresh"):
            evidence.capture(evidence.BUNDLE)
        with self.assertRaisesRegex(ValueError, "fresh"):
            evidence.seal(evidence.BUNDLE, None, None)


    def test_historical_aliases_bind_exactly_one_authoritative_component(self):
        for key in evidence.RUNS:
            path = evidence.BUNDLE.with_name(key + ".zip")
            with ZipFile(path) as z:
                self.assertEqual(z.namelist(), ["index.json"])
            self.assertLess(path.stat().st_size, 512)
            data = evidence.component(key, index=path)
            self.assertEqual(data["engine"]["evaluations"], len(data["receipts"]))
            other = "minimal" if key == "search" else "search"
            with self.assertRaisesRegex(ValueError, "index"):
                evidence.component(other, index=path)

    def test_native_panels_keep_reference_sound_and_use_one_session(self):
        verification = self.result["verification"]
        rows = verification["bounded"]["results"]
        refs = {row["task"]: row for row in rows if row["group"] == "reference"}
        for tid, n in {"01": 35, "03": 131, "04": 147, "07": 45}.items():
            row = refs[tid]
            self.assertEqual(row["status"], "verified")
            self.assertEqual(row["certificate"]["scope"]["canonical_ledgers"], n)
            self.assertEqual(row["verdicts"], {"consistent_and_exact": row["counts"]["laws"]})
        self.assertEqual(sum(x["engine"]["engine_starts"] for x in verification.values()), 1)
        self.assertEqual(verification["minimal"]["engine"]["continued_from"], "bounded")
