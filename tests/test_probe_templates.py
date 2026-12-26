"""Starter models use only synthetic inputs, including those seeded from CSV files."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

if not __package__:
    import _checkout

from context_axioms import ADD, IDLE
from probe_schema import contract, pool
from probe_templates import from_csv, templates


class TemplateTests(unittest.TestCase):
    def test_starters_are_editable_independent_models(self):
        starters = {item["id"]: item for item in templates()}
        self.assertEqual(list(starters), ["support", "retail", "inventory"])
        self.assertEqual(len(starters["support"]["schema"]["keys"]), 2)
        self.assertEqual(starters["inventory"]["schema"]["axioms"], [IDLE, ADD + "@entity"])
        self.assertIn(ADD, starters["retail"]["schema"]["axioms"])
        for item in starters.values():
            with self.subTest(model=item["title"]):
                self.assertRegex(item["formula"], r"^\w+ \w+ =\n\S")
                self.assertEqual(len(pool(item["schema"], 0)), 72)
        starters["support"]["schema"]["keys"].clear()
        self.assertEqual(len(templates()[0]["schema"]["keys"]), 2)


class CSVTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def source(self, table, text):
        path = self.folder / f"data = {table}.csv"
        path.write_text(text, encoding="utf-8-sig")
        return f"{table}={path}"

    def test_shared_axes_inactive_date_and_anonymous_domains(self):
        spec = from_csv([
            self.source("Sales", "LineID,Store ID,SoldOn,ShippedOn,Amount,Units,Buyer,Postcode\n"
                        '31,14,2025-04-05,2025-04-07,937.23,35,"Sample, Person",00005\n'
                        "32,16,2025-04-17,2025-04-18,-12,4,,00201\n"),
            self.source("Returns", "Store,Day,Fee\nWest,2025-05-01,14.95\n")
        ])
        self.assertEqual(spec["measure_table"], "Sales")
        self.assertEqual(spec["keys"], {"Sales": "LineID", "Returns": "RowID"})
        self.assertEqual(spec["schema"]["Sales"], {
            "LineID": "int64", "Store ID": "string", "SoldOn": "dateTime", "ShippedOn": "dateTime",
            "Amount": "double", "Units": "int64", "Buyer": "string", "Postcode": "string"})
        self.assertEqual(spec["domains"]["Sales"]["Amount"], [-1.5, 1.5])
        self.assertIn(None, spec["domains"]["Sales"]["Buyer"])
        self.assertEqual([r["fromColumn"] for r in contract(spec)["relationships"] if not r["active"]],
                         ["ShippedOn"])
        self.assertEqual(spec["axioms"], [IDLE])
        for sensitive in ("Sample", "00005", "937.23", "West", "2025-05-01"):
            self.assertNotIn(sensitive, json.dumps(spec))
        self.assertEqual(len(pool(spec, 42)), 72)

    def test_missing_axes_duplicate_keys_and_dimension_name_clashes(self):
        spec = from_csv([self.source("E", "RowID,Date,Notes\n1,not a date,open\n1,2025-02-29,closed\n"),
                         self.source("D", "Title,Unused\n")])
        self.assertEqual(spec["keys"]["E"], "_RowID")
        self.assertEqual(spec["schema"]["E"]["_Date"], "dateTime")
        self.assertEqual(spec["schema"]["E"]["Date"], "string")
        self.assertEqual(spec["schema"]["D"]["Entity"], "string")
        self.assertEqual(contract(spec)["axes"], [("_E", "Entity"), ("_D", "Date")])

    def test_reads_only_the_first_hundred_records(self):
        source = self.source("Logs", "Hours\n" + "1\n" * 100 + "malformed,record\n")
        self.assertEqual(from_csv([source])["schema"]["Logs"]["Hours"], "int64")

    def test_headers_alone_recover_common_axis_names(self):
        spec = from_csv([self.source("销售", "客户编号,门店编号,交易日期,金额\n")])
        self.assertEqual([r["fromColumn"] for r in spec["relationships"]], ["门店编号", "交易日期"])
        self.assertEqual(spec["schema"]["销售"]["交易日期"], "dateTime")

    def test_rejects_invalid_specs_files_and_headers(self):
        first = self.source("Sales", "id\n42\n")
        for specs in ([], [first] * 5, [first, first.replace("Sales=", "sales=")],
                      ["missing.csv"], [f"Logs={self.folder}"]):
            with self.subTest(specs=specs), self.assertRaises(ValueError):
                from_csv(specs)
        for text in ("", "Store,store\n", "Store,Date,\n", "A,B\n1\n", 'A\n"unterminated\n'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                from_csv([self.source("Sales", text)])


if __name__ == "__main__":
    unittest.main()
