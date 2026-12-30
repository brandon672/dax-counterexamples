"""Rebuild the structural census from de-identified evidence, with no network access."""
import csv
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studies/external-validation"))
try:
    import census
finally:
    sys.path.pop(0)


def rows(payload, key):
    return list(csv.DictReader(StringIO(payload[key].decode())))


class SealedIntake(unittest.TestCase):
    def test_structural_denominators_and_unknown_rates(self):
        with patch("socket.socket.connect", side_effect=AssertionError):
            payload = census.load()
            result = census.verify(payload)
        self.assertEqual((result["files"], result["nonempty"], result["definitions"]), (8, 7, 493))
        self.assertEqual((result["projected"], result["formal_native_requests"]), (0, 0))
        self.assertTrue(all(v is None for v in result["unestimable"].values()))
        self.assertEqual(result["leave_one_source_out"][3]["remaining"], 146)
        self.assertEqual(sum(int(r["flagged"]) for r in rows(payload, "blockers.csv")), 1037)
        exclusions = rows(payload, "excluded.csv")
        self.assertEqual(len({r["target"] for r in exclusions}), 493)
        self.assertEqual(sum("|" in r["reasons"] for r in exclusions), 393)
        self.assertEqual(len(rows(payload, "budget-grid.csv")), 96)
        self.assertTrue(all(r["detection"] == "NA" for r in rows(payload, "budget-grid.csv")))
        for name in ("responses", "native-receipts", "trajectories", "witnesses", "deletion-proofs"):
            self.assertEqual(json.loads(payload[name + ".json"]), dict(state="not_reached", records=[]))

    def test_receipt_or_derived_result_tampering_fails_even_with_rehashed_manifest(self):
        for filename in ("S01.json", "results.json", "chain.json", "protocol.md"):
            p = census.load()
            if filename == "S01.json":
                rec = json.loads(p[filename])
                rec["measures"][0]["issues"] = []
                p[filename] = census.encode(rec)
            elif filename == "chain.json":
                steps = json.loads(p[filename])
                steps[1]["eligible"] = ["unapproved"]
                p[filename] = census.encode(steps)
            else:
                p[filename] += b" "
            manifest = json.loads(p["manifest.json"])
            manifest[filename] = census.digest(p[filename])
            p["manifest.json"] = census.encode(manifest)
            with self.subTest(filename=filename), self.assertRaises(ValueError):
                census.verify(p)

    def test_minimal_metadata_and_standalone_replay(self):
        p = census.load()
        for sid in census.SOURCES:
            record = json.loads(p[sid + ".json"])
            for t in record["schema"]["tables"]:
                self.assertEqual(set(t), {"kind", "columns", "calculated_columns", "measures"})
            for m in record["measures"]:
                self.assertEqual(set(m), {"home", "id", "scanned", "direct", "dependencies", "issues", "projected"})
        self.assertEqual(census.digest(census.ARCHIVE.read_bytes()), census.SEAL.read_text().split()[0])
        with TemporaryDirectory() as folder, ZipFile(census.ARCHIVE) as archive:
            self.assertTrue(all(Path(name).name == name for name in archive.namelist()))
            archive.extractall(folder)
            run = subprocess.run([sys.executable, "-I", "-B", "census.py", "--check"],
                                 cwd=folder, capture_output=True, check=True)
            self.assertIn(b"493 definitions", run.stdout)
