"""Metadata resolution is separate from compiling a model in Tabular."""
from copy import deepcopy
import os
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

from measure_graph import analyze


def fixture(**expressions):
    sales = dict(name="Sales", columns=[dict(name=c) for c in ("Amount", "Order", "Ship", "Store")],
                 measures=[dict(name="Gross", expression="SUM ( Sales[Amount] )")])
    calendar = dict(name="Calendar", columns=[dict(name="Day")])
    stores = dict(name="Store's", columns=[dict(name="Store"), dict(name="A]B")])
    home = dict(name="KPI", measures=[dict(name=k, expression=v) for k, v in expressions.items()])
    links = [dict(fromTable="Sales", fromColumn=c, toTable="Calendar", toColumn="Day", isActive=i == 0)
             for i, c in enumerate(["Order", "Ship"])]
    return dict(tables=[home, sales, calendar, stores], relationships=links)


def inspect(doc):
    return {row["name"]: row for row in analyze(doc)}


class MeasureGraphTests(unittest.TestCase):
    def test_top_level_sum_can_bind_only_its_own_home_column(self):
        doc = fixture(Total="SUM([Amount])", Iterated="SUMX(Sales,[Amount])",
                      Dependent="[Total]", MissingHome="SUM([Order])")
        doc["tables"][0]["columns"] = [dict(name="Amount")]
        items = inspect(doc)
        self.assertEqual(items["Total"]["issues"], [])
        self.assertEqual(items["Total"]["columns"], [["KPI", "Amount"]])
        self.assertEqual(items["Dependent"]["unqualified_columns"], [["KPI", "Amount"]])
        self.assertEqual(items["Gross"]["unqualified_columns"], [])
        self.assertIn("missing_reference: [Order]", items["MissingHome"]["issues"])
        self.assertIn("ambiguous_reference: [Amount]", items["Iterated"]["issues"])
        doc["tables"][1]["measures"].append(dict(name="Amount", expression="4"))
        self.assertIn("ambiguous_reference: [Amount]", inspect(doc)["Total"]["issues"])

    def test_resource_limits_fail_closed(self):
        with patch("measure_graph._MAX_NODES", 2), self.assertRaisesRegex(ValueError, "graph size"):
            analyze(fixture(A="2", B="3"))
        with patch("measure_graph._MAX_CLOSURE_WORK", 6), self.assertRaisesRegex(ValueError, "graph density"):
            analyze(fixture(A="[B]", B="[Gross]"))

    @unittest.skipUnless(os.environ.get("DAXLAB_TEST_NATIVE") == "1", "Local Power BI integration")
    def test_native_home_binding_and_iterator_binding_are_different(self):
        from context_external import _request
        from context_native import checked_rows
        from minimize_native import NativeSession
        from probe_schema import contract

        spec = dict(schema={"E": {"Entity": "string"}, "D": {"Date": "dateTime"}},
                    keys={}, relationships=[], axioms=["idle_member_invariance"])
        members = dict(entities=["A"], dates=["2025-01-01"])
        tables = {"E": [dict(Entity="A")], "D": [dict(Date="2025-01-01")]}
        for table, amount in (("Sales", 230), ("Credits", 5)):
            spec["schema"][table] = dict(ID="int64", Shop="string", Sold="dateTime", Amount="int64")
            spec["keys"][table] = "ID"
            spec["relationships"].extend([
                dict(fromTable=table, fromColumn="Shop", toTable="E", toColumn="Entity"),
                dict(fromTable=table, fromColumn="Sold", toTable="D", toColumn="Date")])
            tables[table] = [dict(ID=1, Shop="A", Sold="2025-01-01", Amount=amount)]
        case = dict(tables=tables, left=members, right=members)
        with NativeSession() as session:
            for home, expr, expected in (("Sales", "SUM([Amount])", 230),
                                         ("Credits", "SUM([Amount])", 5),
                                         ("Sales", "SUMX(Credits,[Amount])", 5)):
                spec["measure_table"] = home
                request = _request(spec, contract(spec), expr, case, ("left", "right"))
                rows, errors = checked_rows(request, session.evaluate(request), 2)
                self.assertFalse(errors)
                self.assertTrue(all(r["CandidateValue"] == expected and not r["CandidateError"] for r in rows))

    def test_minimal_diamond_and_explicit_inactive_link(self):
        doc = fixture(Net="DIVIDE([billed], [Units])",
                      Billed="CALCULATE('Sales'[Gross], USERELATIONSHIP('Calendar'[Day], SALES[Ship]))",
                      Units="DIVIDE([Gross],COUNTROWS(Sales))",
                      Other="SUMX( Sales, [Unknown] )")
        original = deepcopy(doc)
        result = inspect(doc)["Net"]
        self.assertEqual(doc, original)
        self.assertEqual(result["direct"], ["Billed", "Units"])
        self.assertEqual(result["dependencies"], ["Gross", "Billed", "Units"])
        self.assertEqual(result["columns"], [["Calendar", "Day"], ["Sales", "Amount"], ["Sales", "Ship"]])
        self.assertEqual(result["tables"], ["Calendar", "Sales"])
        self.assertEqual(result["relations"], [1])
        self.assertEqual(result["issues"], [])

    def test_nested_iterators_and_var_scopes_preserve_dax_source(self):
        lines = ["VAR Gross = 1", "VAR shops = VALUES('Store''s'[A]]B])",
                 "RETURN SUMX(shops, VAR n = [Gross] RETURN n + Gross)"]
        result = inspect(fixture(Report=lines))["Report"]
        self.assertEqual(result["expression"], "\n".join(lines))
        self.assertEqual(result["direct"], ["Gross"])
        self.assertEqual(result["columns"], [["Sales", "Amount"], ["Store's", "A]B"]])
        self.assertEqual(result["issues"], [])

    def test_qualifiers_and_bare_physical_table_references(self):
        doc = fixture(Count="COUNTROWS('Store''s')", Iterate="SUMX( Sales, [Amount])",
                      Summary="SUMX(ALL(Calendar), CALCULATE('KPI'[Count]))",
                      User="VAR x = COUNTROWS(Sales) RETURN x + [Gross]")
        items = inspect(doc)
        self.assertEqual(items["Count"]["tables"], ["Store's"])
        self.assertEqual(items["Iterate"]["columns"], [["Sales", "Amount"]])
        self.assertEqual(items["Summary"]["tables"], ["Calendar", "Store's"])
        self.assertEqual(items["User"]["direct"], ["Gross"])
        self.assertTrue(all(not r["issues"] for r in items.values()))

    def test_names_inside_comments_and_literals_are_opaque(self):
        text = ('-- [Unused]\nVAR note = "fake ""Sales[Order]"" and ""[Gone]""" '
                '/* [Oops] */ RETURN 1 + [Gross] // Userelationship(No[X],No[Y])')
        item = inspect(fixture(Revenue=text))["Revenue"]
        self.assertEqual(item["direct"], ["Gross"])
        self.assertEqual(item["columns"], [["Sales", "Amount"]])
        self.assertEqual(item["issues"], [])

    def test_collisions_and_absent_qualifiers_do_not_guess(self):
        doc = fixture(Duplicate="[Store]", BadHome="'Store''s'[Gross]", Unknown="Missing[Amount]",
                      Collision="[Gross]", Named="Sales[Gross]", Column="Calendar[Gross]")
        doc["tables"][2]["columns"].append(dict(name="Gross"))
        result = inspect(doc)
        self.assertIn("ambiguous_reference: [Store]", result["Duplicate"]["issues"])
        self.assertIn("ambiguous_reference: [Gross]", result["Collision"]["issues"])
        self.assertEqual(result["Named"]["direct"], ["Gross"])
        self.assertEqual(result["Column"]["columns"], [["Calendar", "Gross"]])
        self.assertIn("missing_reference: Store's[Gross]", result["BadHome"]["issues"])
        self.assertIn("missing_table: MISSING", result["Unknown"]["issues"])

    def test_duplicate_measure_names_and_missing_transitive_reference(self):
        doc = fixture(Price="[Gross]", Net="[Margin]", Margin="[Gone]")
        doc["tables"][2]["measures"] = [dict(name="gRoSs", expression="0")]
        result = inspect(doc)
        self.assertIn("ambiguous_reference: [Gross]", result["Price"]["issues"])
        self.assertIn("ambiguous_measure: Gross", result["Gross"]["issues"])
        self.assertIn("missing_reference: [Gone]", result["Net"]["issues"])
        self.assertTrue(result["Net"]["parsed"])

    def test_cycles_propagate_only_to_affected_callers(self):
        result = inspect(fixture(Parent="[A]", A="[B]", B="[C]", C="[A]", Self="[Self]"))
        self.assertIn("cycle: A -> B -> C -> A", result["Parent"]["issues"])
        self.assertIn("cycle: Self -> Self", result["Self"]["issues"])
        self.assertEqual(result["Self"]["dependencies"], [])
        self.assertFalse(result["Gross"]["issues"])

    def test_absent_duplicate_and_dynamic_relationships(self):
        doc = fixture(Active="CALCULATE([Gross], CROSSFILTER(Sales[Order], Calendar[Day], BOTH))",
                      Unknown="CALCULATE([Gross], USERELATIONSHIP(Sales[Amount], Calendar[Day]))",
                      Indirect="CALCULATE([Gross], USERELATIONSHIP([Order], [Day]))")
        items = inspect(doc)
        self.assertEqual(items["Active"]["relations"], [0])
        self.assertFalse(items["Active"]["issues"])
        self.assertIn("missing_relationship", items["Unknown"]["issues"][0])
        self.assertIn("unsupported_relationship", items["Indirect"]["issues"][0])
        doc["relationships"].append(doc["relationships"][0])
        self.assertIn("ambiguous_relationship", inspect(doc)["Active"]["issues"][0])

    def test_unsupported_calculation_features_are_visible(self):
        doc = fixture(Dynamic="SELECTEDMEASURE()", Derived="SUM(Sales[Derived])", Users="COUNTROWS(Calendar)",
                      Extended='SUMX(ADDCOLUMNS(Sales, "X", [Gross]), [X])')
        doc["tables"][1]["columns"].append(dict(name="Derived", type="calculated", expression="1"))
        doc["tables"][2]["partitions"] = [dict(source=dict(type="calculated"))]
        items = inspect(doc)
        self.assertFalse(items["Gross"]["issues"])
        self.assertIn("calculated_column: Sales[Derived]", items["Derived"]["issues"])
        self.assertIn("calculated_table: Calendar", items["Users"]["issues"])
        self.assertIn("unsupported_function: SELECTEDMEASURE", items["Dynamic"]["issues"])
        self.assertIn("unsupported_function: ADDCOLUMNS", items["Extended"]["issues"])
        doc["tables"].append(dict(name="Time", calculationGroup={}))
        self.assertIn("calculation_group: Time", inspect(doc)["Gross"]["issues"])

    def test_malformed_measures_preserve_inventory(self):
        expr = ["", "/* bad", "VAR [X] = 1 RETURN 2", 'SUM(Sales[Amount]', '"string', '[Open', "'Table", None]
        nodes = analyze(fixture(**{f"T{i}": e for i, e in enumerate(expr)}))
        self.assertEqual(len(nodes), len(expr) + 1)
        for item in nodes[:-1]:
            self.assertFalse(item["parsed"])
            self.assertTrue(item["issues"][0].startswith("parse_error: "))


if __name__ == "__main__":
    unittest.main()
