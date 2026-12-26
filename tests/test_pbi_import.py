"""Import model metadata without loading a processor, a report or its data sources."""
from copy import deepcopy
from io import BytesIO
import json
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

if not __package__:
    import _checkout

from context_axioms import IDLE
from pbi_import import import_model, list_measures
from probe_schema import contract, pool


def fixture():
    return {"model": {
        "tables": [
            {"name": "Date", "dataCategory": "Time",
             "partitions": [{"source": {"type": "calculated", "expression": "CALENDARAUTO()"}}],
             "columns": [{"name": "Date", "type": "calculatedTableColumn", "dataType": "dateTime",
                          "isKey": True}]},
            {"name": "Stores", "columns": [{"name": "Store", "dataType": "string", "isKey": True}]},
            {"name": "Sales", "partitions": [{"source": {"type": "m", "expression": "private-query"}}],
             "columns": [{"name": "Store", "dataType": "string"},
                         {"name": "Ordered", "dataType": "dateTime"},
                         {"name": "PaidOn", "dataType": "dateTime"},
                         {"name": "Amount", "dataType": "decimal"},
                         {"name": "LineID", "dataType": "int64", "isKey": True}],
             "measures": [{"name": "Revenue", "expression": "SUM ( Sales[Amount] )"},
                          {"name": "Cash Received", "expression": [
                               "CALCULATE ( SUM ( Sales[Amount] ),",
                               "    USERELATIONSHIP ( Sales[PaidOn], 'Date'[Date] ) )"]}]},
        ],
        "relationships": [
            {"fromTable": "Sales", "fromColumn": "Store", "toTable": "Stores", "toColumn": "Store"},
            {"fromTable": "Sales", "fromColumn": "Ordered", "toTable": "Date", "toColumn": "Date"},
            {"fromTable": "Sales", "fromColumn": "PaidOn", "toTable": "Date", "toColumn": "Date",
             "isActive": False},
        ],
        "dataSources": [{"connectionString": "private-source"}]
    }}


def pbit(doc, encoding="utf-16-le"):
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as z:
        z.writestr("DataModelSchema", json.dumps(doc, ensure_ascii=False).encode(encoding))
        z.writestr("Connections", "private-connection")
    return buffer.getvalue()


def bim(doc):
    return import_model(json.dumps(doc).encode("utf-8"), "model.bim")


class ImportTests(unittest.TestCase):
    def test_template_and_database_have_identical_usable_projections(self):
        doc = fixture()
        doc["model"]["tables"][2]["measures"][0]["name"] = "门店销售额"
        data = json.dumps(doc, ensure_ascii=False)
        expected = bim(doc)
        sources = [(pbit(doc, enc), "Use.PBIT") for enc in ("utf-16-le", "utf-16", "utf-8")]
        sources += [(data.encode(enc), "sales.bim") for enc in ("utf-8", "utf-8-sig")]
        for raw, name in sources:
            with self.subTest(name=name):
                self.assertEqual(import_model(raw, name), expected)
                self.assertEqual(list_measures(raw, name), expected["measures"])
        self.assertEqual(expected, bim(doc["model"]))
        self.assertEqual(expected, bim({"createOrReplace": {"database": doc}}))
        self.assertNotIn("private-", json.dumps(expected))
        self.assertEqual(expected["measures"][0], {
            "table": "Sales", "name": "门店销售额", "expression": "SUM ( Sales[Amount] )"})
        self.assertIn("\n    USERELATIONSHIP", expected["measures"][1]["expression"])
        schema = expected["schema"]
        self.assertEqual(schema["axes"], {"date": ["Date", "Date"], "entity": ["Stores", "Store"]})
        self.assertEqual(schema["schema"]["Sales"]["Amount"], "double")
        self.assertEqual(schema["measure_table"], "Sales")
        self.assertEqual(schema["keys"], {"Sales": "LineID"})
        self.assertEqual(schema["axioms"], [IDLE])
        links = contract(schema)["relationships"]
        self.assertEqual([link["fromColumn"] for link in links if not link["active"]], ["PaidOn"])
        self.assertEqual(len(pool(schema, 27)), 72)

    def test_hidden_dates_and_calculated_noise_do_not_change_the_star(self):
        doc = fixture()
        tables = doc["model"]["tables"]
        for name in ("LocalDateTable_456", "DateTableTemplate_abc"):
            tables.append({"name": name, "isHidden": True,
                           "columns": [{"name": "Date", "dataType": "dateTime"}]})
            doc["model"]["relationships"].append({
                "fromTable": "Sales", "fromColumn": "PaidOn", "toTable": name, "toColumn": "Date"})
        tables.append({"name": "Metrics", "partitions": [{"source": {"type": "calculated"}}],
                       "measures": [{"name": "Lines", "expression": "COUNTROWS(Sales)"}]})
        tables[2]["columns"].append({"name": "Derived", "type": "calculated", "dataType": "int64"})
        result = bim(doc)
        self.assertEqual(result["schema"], bim(fixture())["schema"])
        self.assertEqual(result["measures"][-1]["table"], "Metrics")
        self.assertTrue(any("Derived" in message for message in result["warnings"]))

    def test_hidden_integer_keys_bidirectional_and_plain_calendar(self):
        doc = fixture()
        calendar, stores, sales = doc["model"]["tables"]
        del calendar["dataCategory"], calendar["partitions"]
        for col in (stores["columns"][0], sales["columns"][0]):
            col.update(dataType="int64", isHidden=True)
        link = doc["model"]["relationships"][0]
        link.update(crossFilteringBehavior="bothDirections", fromTable="SALES", toColumn="store")
        result = bim(doc)
        spec = result["schema"]
        self.assertEqual(spec["relationships"][0]["crossFilteringBehavior"], "bothDirections")
        self.assertEqual(spec["schema"]["Stores"]["Store"], "string")
        self.assertEqual(spec["schema"]["Sales"]["Store"], "string")
        self.assertTrue(any("numeric ID" in w for w in result["warnings"]))
        self.assertEqual(len(pool(spec, 0)), 72)

    def test_synthetic_star_uses_time_category_and_skips_calculated_fact(self):
        doc = fixture()
        model = doc["model"]
        sales = model["tables"][2]
        sales["columns"].extend([
            {"name": "RowNumber", "type": "rowNumber", "dataType": "int64", "isKey": True},
            {"name": "Shipping", "dataType": "dateTime"},
            {"name": "Product", "dataType": "string"},
        ])
        model["tables"].extend([
            {"name": "Arrival", "columns": [{"name": "Day", "dataType": "dateTime", "isKey": True}]},
            {"name": "Product", "columns": [{"name": "Product", "dataType": "string", "isKey": True}]},
            dict(sales, name="Calculated", measures=[], partitions=[{"source": {"type": "calculated"}}]),
        ])
        model["relationships"].extend([
            dict(fromTable="Sales", fromColumn="Shipping", toTable="Arrival", toColumn="Day"),
            dict(fromTable="Sales", fromColumn="Product", toTable="Product", toColumn="Product"),
            dict(fromTable="Calculated", fromColumn="Store", toTable="Stores", toColumn="Store"),
            dict(fromTable="Calculated", fromColumn="Ordered", toTable="Date", toColumn="Date"),
        ])
        result = bim(doc)
        self.assertEqual(set(result["schema"]["schema"]), {"Date", "Stores", "Sales"})
        self.assertEqual(result["schema"]["keys"], {"Sales": "LineID"})
        self.assertNotIn("RowNumber", result["schema"]["schema"]["Sales"])
        self.assertTrue(any("shared star" in warning for warning in result["warnings"]))

    def test_relationship_columns_survive_the_draft_width_limit(self):
        doc = fixture()
        metadata = doc["model"]["tables"][2]["columns"]
        metadata[:0] = [dict(name=f"Field{i}", dataType="int64") for i in range(25)]
        metadata.insert(0, dict(name="Tax %", dataType="double"))
        result = bim(doc)
        columns = result["schema"]["schema"]["Sales"]
        self.assertEqual(len(columns), 24)
        self.assertTrue({"LineID", "Store", "Ordered", "PaidOn", "Amount"} <= columns.keys())
        self.assertNotIn("Tax %", columns)
        self.assertTrue(any("excess" in warning for warning in result["warnings"]))
        self.assertEqual(len(pool(result["schema"], 13)), 72)

    def test_four_shared_facts_synthetic_row_keys_and_overflow(self):
        doc = fixture()
        model = doc["model"]
        for i in range(1, 5):
            table = deepcopy(model["tables"][2])
            table["name"] = name = f"Ledger{i}"
            table.pop("measures")
            table["columns"][-1] = {"name": "RowID", "dataType": "string"}
            model["tables"].append(table)
            model["relationships"].extend(dict(r, fromTable=name) for r in model["relationships"][:3])
            if i < 4:
                spec = bim(doc)["schema"]
                self.assertEqual(len(spec["keys"]), i + 1)
                self.assertEqual(spec["keys"][name], "_RowID")
                self.assertEqual(len(pool(spec, 7)), 72)
        with self.assertRaisesRegex(ValueError, "four facts"):
            bim(doc)

    def test_ambiguous_axes_fail_but_dax_can_still_be_listed(self):
        doc = fixture()
        model = doc["model"]
        model["tables"].append({"name": "Teams", "columns": [
            {"name": "Team", "dataType": "string", "isKey": True}]})
        model["tables"][2]["columns"].append({"name": "Team", "dataType": "string"})
        model["relationships"].append(dict(fromTable="Sales", fromColumn="Team",
                                           toTable="Teams", toColumn="Team"))
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            bim(doc)
        self.assertEqual(len(list_measures(pbit(doc), "example.pbit")), 2)
        model["relationships"] = []
        with self.assertRaisesRegex(ValueError, "shared fact"):
            bim(doc)
        self.assertEqual(len(list_measures(json.dumps(doc).encode(), "example.bim")), 2)

    def test_unrelated_one_to_one_does_not_invalidate_a_star(self):
        doc = fixture()
        model = doc["model"]
        for table in ("Other", "Extension"):
            model["tables"].append(dict(name=table, columns=[dict(name="ID", dataType="int64")]))
        model["relationships"].append(dict(fromTable="Other", fromColumn="ID", toTable="Extension",
                                           toColumn="ID", fromCardinality="one"))
        result = bim(doc)
        self.assertEqual(result["schema"], bim(fixture())["schema"])
        self.assertTrue(any("many-to-one" in message for message in result["warnings"]))

    def test_surrogate_calendar_joins_are_distinct_from_the_slicer(self):
        for dim, field, customer in (("Date", "Date", "Customer"),
                                     ("DimDate", "FullDateAlternateKey", "DimCustomer")):
            with self.subTest(dim=dim):
                roles = ["DueDateKey", "ShipDateKey", "OrderDateKey"]
                calendar = [dict(name=f"Field{i}", dataType="string") for i in range(25)]
                calendar += [dict(name="DateKey", dataType="int64"), dict(name=field, dataType="dateTime")]
                keys = ["ProductKey", "CustomerKey", *roles]
                tables = [dict(name=dim, columns=calendar),
                          dict(name="Product", columns=[dict(name="ProductKey", dataType="int64")]),
                          dict(name=customer, columns=[dict(name="CustomerKey", dataType="int64")]),
                          dict(name="Sales", columns=[dict(name=k, dataType="int64") for k in keys])]
                links = [dict(fromTable="Sales", fromColumn=k, toTable=t, toColumn=k)
                         for k, t in zip(keys, ("Product", customer))]
                links.extend(dict(fromTable="Sales", fromColumn=k, toTable=dim, toColumn="DateKey",
                                  isActive=k == "DueDateKey") for k in roles)
                result = import_model(pbit(dict(tables=tables, relationships=links)), "input.pbit")
                spec = result["schema"]
                self.assertEqual(spec["axes"], dict(date=[dim, field], entity=[customer, "CustomerKey"]))
                self.assertTrue(any("Product" in message for message in result["warnings"]))
                self.assertTrue(any("YYYYMMDD" in message for message in result["warnings"]))
                self.assertEqual(spec["schema"][dim]["DateKey"], "int64")
                self.assertEqual(spec["schema"][dim][field], "dateTime")
                date_links = [r for r in spec["relationships"] if r["toTable"] == dim]
                self.assertEqual([r["toColumn"] for r in date_links], ["DateKey"] * 3)
                self.assertEqual([r["active"] for r in date_links], [True, False, False])
                self.assertTrue(all(spec["schema"]["Sales"][k] == "int64" for k in roles))
                for _, case in pool(spec, 29):
                    calendar = case["tables"][dim]
                    days = {int(row[field].replace("-", "")) for row in calendar}
                    self.assertEqual({row["DateKey"] for row in calendar}, days)
                    self.assertTrue(all(row[k] in days for row in case["tables"]["Sales"] for k in roles))

    def test_integer_calendar_requires_an_unambiguous_slicer(self):
        doc = fixture()
        calendar, _, sales = doc["model"]["tables"]
        del calendar["partitions"]
        calendar["columns"] = [dict(name="DayKey", dataType="int64")]
        for i in (1, 2):
            sales["columns"][i]["dataType"] = "int64"
            doc["model"]["relationships"][i]["toColumn"] = "DayKey"
        for fields in ([], ["MonthStart", "MonthEnd"]):
            calendar["columns"][1:] = [dict(name=k, dataType="dateTime") for k in fields]
            with self.assertRaisesRegex(ValueError, r"integer Date\[DayKey\].*dateTime.*both sides"):
                bim(doc)
        calendar["columns"].append(dict(name="Date", dataType="dateTime"))
        self.assertEqual(bim(doc)["schema"]["axes"]["date"], ["Date", "Date"])

    def test_invalid_topologies_do_not_gain_a_silent_default(self):
        for change in (dict(isActive="false"), dict(toColumn="missing"), dict(toTable="missing"),
                       dict(toCardinality="many"), dict(crossFilteringBehavior="automatic"),
                       dict(fromColumn="LineID")):
            doc = fixture()
            doc["model"]["relationships"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                bim(doc)

    def test_only_the_unique_bounded_root_schema_can_be_read(self):
        malformed = BytesIO()
        with ZipFile(malformed, "w") as z:
            z.writestr("../DataModelSchema", b"{}")
        duplicate = BytesIO()
        with ZipFile(duplicate, "w") as z:
            z.writestr("DataModelSchema", b"{}")
            z.writestr("datamodelschema", b"{}")
        for raw in (b"bad", pbit([]), pbit({"model": {}}), malformed.getvalue(), duplicate.getvalue()):
            with self.assertRaises(ValueError):
                import_model(raw, "model.pbit")
        raw = pbit({"model": {"padding": "x" * 6000}})
        with patch("pbi_import.MAX_MODEL_BYTES", 1024):
            self.assertLess(len(raw), 1024)
            with self.assertRaisesRegex(ValueError, "uncompressed"):
                import_model(raw, "template.pbit")
            with self.assertRaisesRegex(ValueError, "16 MiB"):
                import_model(b"x" * 1025, "model.bim")

    def test_bad_measure_text_and_json_are_rejected(self):
        for bad in ([1, "x"], {}, "x\0", "\ud800"):
            doc = fixture()
            doc["model"]["tables"][2]["measures"][0]["expression"] = bad
            with self.assertRaises(ValueError):
                bim(doc)
        for data in (b"\xff", b"{", b'{"tables":[],"tables":[]}', b'{"model":{"tables":"x"}}'):
            with self.assertRaises(ValueError):
                list_measures(data, "model.bim")
        with self.assertRaisesRegex(ValueError, "pbix"):
            import_model(b"example", "file.pbix")


if __name__ == "__main__":
    unittest.main()
