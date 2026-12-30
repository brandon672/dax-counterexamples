"""Only invented metadata and schedules. No external input here."""
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

if not __package__:
    import _checkout

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studies/external-validation"))
try:
    import intake
    import capture
    import registration as reg
finally:
    sys.path.pop(0)


def toy_bytes():
    spec = reg.toy()
    tables = [dict(name=t, columns=[dict(name=c, dataType=typ, isKey=c in ("Date", "Entity", "K"))
                                    for c, typ in fields.items()]) for t, fields in spec["schema"].items()]
    tables[-1].update(measures=[dict(name="Test", expression="SUM(F[X])"),
                                dict(name="Broken", expression="[Missing private identifier]")],
                      partitions=[dict(source=dict(type="m", expression="private-query"))])
    return json.dumps(dict(model=dict(tables=tables, relationships=spec["relationships"],
                                       dataSources=[dict(connectionString="private-string")])))


class Intake(unittest.TestCase):
    def test_anonymous_physical_schema(self):
        meta = toy_bytes()
        file = BytesIO()
        with ZipFile(file, "w") as z:
            z.writestr("DataModelSchema", meta.encode("utf-16-le"))
            z.writestr("Report/Layout", "private-layout")
        for b, path in [(file.getvalue(), "x.pbit"), (meta.encode(), "x.bim")]:
            record = intake.profile(b, dict(path=path, id="demo"))
            self.assertEqual((record["total"], record["projected"]), (2, 1))
            self.assertEqual(record["disposition"], "pending")
            self.assertNotIn("private", json.dumps(record))
            self.assertNotIn("SUM(", json.dumps(record))
            self.assertEqual(record["reasons"], {"missing_reference": 1})

    def test_queue_and_unreadable_status(self):
        records = [dict(id=f"S{i:02d}", disposition="pending") for i in range(1, 6)]
        self.assertIsNone(intake.next_source(records))
        records[1]["disposition"] = "no_projection"
        self.assertEqual(intake.next_source(records)["id"], "S06")
        records.append(dict(id="S06", disposition="pending"))
        self.assertIsNone(intake.next_source(records))
        records[-1]["id"] = "S07"
        with self.assertRaises(ValueError):
            intake.next_source(records)
        invalid = intake.profile(b"invalid", dict(id="toy", path="toy.bim"))
        self.assertIsNone(invalid["total"])
        self.assertEqual(invalid["disposition"], "unreadable")

    def test_frozen_chain_and_clearance(self):
        fake = reg.sources()
        license_data = b"toy-only"
        fake[0].update(path="toy.bim", license_blob=intake.blob(license_data))
        def reader(source, filename):
            return license_data if filename == "LICENSE" else toy_bytes().encode()
        clearance = dict(id="S01", scope="toy", revision=fake[0]["revision"],
                         license_blob=fake[0]["license_blob"])
        with TemporaryDirectory() as d, patch.object(reg, "sources", return_value=fake), patch.object(intake, "check"):
            with self.assertRaises(ValueError):
                intake.collect_one(d, "test", dict(clearance, scope=None), read=reader)
            record = intake.collect_one(d, "test", clearance, read=reader)
            self.assertEqual(intake.verify_chain([record], "test"), record["digest"])
            record["projected"] = 2
            with self.assertRaises(ValueError):
                intake.verify_chain([record], "test")
        with self.assertRaises(ValueError):
            intake.read_pinned(fake[0], "bogus")

    def test_locks_and_budget(self):
        spec = reg.toy()
        for enabled, expected in ((False, 96), (True, 528)):
            plan = capture.plan(spec, enabled)
            ids = [k for k, _ in capture.prepare(spec, plan, "SUM(F[X])", 0)]
            self.assertEqual(len(ids), expected)
            self.assertEqual(len(set(ids)), expected)
        with self.assertRaises(ValueError):
            list(capture.discovery(None, {}, {}))
        with self.assertRaises(ValueError):
            list(capture.discovery(None, dict(status="released_for_discovery", registration=intake.REGISTRATION,
                                               census_lock="c", catalog_lock="t", review_lock="r"),
                                   dict(answers=True)))


if __name__ == "__main__":
    unittest.main()
