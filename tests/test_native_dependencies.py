"""Dependency measures must survive catalog reuse and keep iterator semantics."""
from copy import deepcopy
import os
import unittest

if not __package__:
    import _checkout

from context_axioms import IDLE
from context_native import checked_rows
import context_external
from minimize_native import NativeSession
from probe_schema import contract
from request_identity import input_hash
import shape_cases
import shape_native


TARGET = "[All collected]"


def fixture():
    spec = {
        "schema": {"Shops": {"Site": "string"}, "Calendar": {"Day": "dateTime"},
                   "Sales": {"ID": "int64", "Site": "string", "Ordered": "dateTime",
                             "Paid": "dateTime", "Amount": "int64"}},
        "axes": {"entity": ["Shops", "Site"], "date": ["Calendar", "Day"]},
        "measure_table": "Sales",
        "keys": {"Sales": "ID"},
        "axioms": [IDLE],
        "query_axioms": ["grouping_invariance"],
        "relationships": [
            dict(fromTable="Sales", fromColumn="Site", toTable="Shops", toColumn="Site"),
            dict(fromTable="Sales", fromColumn="Ordered", toTable="Calendar", toColumn="Day"),
            dict(fromTable="Sales", fromColumn="Paid", toTable="Calendar", toColumn="Day", active=False)],
    }
    model = contract(spec)
    spec["measures"] = [
        dict(table="Sales", name="Booking", expression="SUM(Sales[Amount])"),
        dict(table="Shops", name="Collected",
             expression="CALCULATE(Sales[Booking], USERELATIONSHIP(Sales[Paid], 'Calendar'[Day]))"),
        dict(table="Sales", name="All collected", expression="SUMX(VALUES(Shops[Site]), Shops[Collected])"),
    ]
    first, next_day = "2025-06-01", "2025-06-02"
    entries = [("A", first, next_day, 20), ("B", next_day, first, 30), ("A", first, first, 50)]
    case = dict(axiom=IDLE, left=dict(entities=["A", "B"], dates=[first]),
                right=dict(entities=["A", "B", "C"], dates=[first]), tables={
                    "Shops": [dict(Site=s) for s in "ABC"],
                    "Calendar": [dict(Day=d) for d in (first, next_day)],
                    "Sales": [dict(ID=i, Site=s, Ordered=o, Paid=p, Amount=a)
                              for i, (s, o, p, a) in enumerate(entries, 1)]})
    return spec, model, case


def pair(spec, model, case, expr=TARGET):
    return context_external._request(spec, model, expr, case, ("left", "right"))


def grouped(spec, model, case):
    pattern = shape_cases.patterns(spec, model)[0]
    comparison = shape_cases.build(spec, model, case["tables"], case["left"], pattern)
    target = shape_cases.validate(spec, model, comparison)
    return shape_native._request(spec, model, TARGET, comparison, target)


class DependencyRequests(unittest.TestCase):
    def test_body_and_native_identity_on_both_query_paths(self):
        spec, model, case = fixture()
        for build in pair, grouped:
            with self.subTest(query=build.__name__):
                req = build(spec, model, case)
                self.assertEqual(req["task"]["measures"], spec["measures"])
                self.assertEqual(req["formula"], TARGET)
                self.assertIsNone(req["reference"])
                edited = deepcopy(spec)
                edited["measures"][0]["expression"] += " * 2"
                self.assertNotEqual(input_hash(req), input_hash(build(edited, model, case)))
                legacy = dict(spec, measures=[])
                self.assertNotIn("measures", build(legacy, model, case)["task"])
                del legacy["measures"]
                self.assertNotIn("measures", build(legacy, model, case)["task"])


def values(session, request):
    receipt = session.evaluate(request)
    rows, failures = checked_rows(request, receipt, 2)
    if failures or any(row["CandidateError"] for row in rows):
        raise AssertionError("Unexpected execution error")
    return [row["CandidateValue"] for row in rows]


@unittest.skipUnless(os.environ.get("DAXLAB_TEST_NATIVE") == "1", "Local Power BI integration")
class NativeDependencies(unittest.TestCase):
    def test_context_transition_multiple_homes_inactive_date_refresh_and_invalid_definition(self):
        spec, model, case = fixture()
        with NativeSession() as session:
            self.assertEqual(values(session, pair(spec, model, case)), [80, 80])
            self.assertEqual(values(session, grouped(spec, model, case)), [50, 50])
            case["tables"]["Sales"][1]["Amount"] = 35
            case["tables"]["Shops"].reverse()
            self.assertEqual(values(session, pair(spec, model, case)), [85, 85])
            self.assertEqual(session.metrics["catalog_sessions"], 1)
            edited = deepcopy(spec)
            edited["measures"][0]["expression"] += " * 2"
            self.assertEqual(values(session, pair(edited, model, case)), [170, 170])
            self.assertEqual(session.metrics["catalog_sessions"], 2)
            # A plain sum ignores the iterator's row context. A reference to
            # the same calculation as a measure applies the current shop.
            measure = "SUMX(VALUES(Shops[Site]), [Booking])"
            inline = "SUMX(VALUES(Shops[Site]), SUM(Sales[Amount]))"
            self.assertEqual(values(session, pair(spec, model, case, measure)), [70, 70])
            self.assertEqual(values(session, pair(spec, model, case, inline)), [140, 210])
            edited["measures"][0]["expression"] = "[Missing]"
            broken = pair(edited, model, case, "1")
            receipt = session.evaluate(broken)
            self.assertIn("dependency", receipt["result"]["definition_error"])
            with self.assertRaisesRegex(ValueError, "could not define"):
                checked_rows(broken, receipt, 2)

    def test_decimal_storage_preserves_sum_and_rejects_rounding(self):
        spec, model, case = fixture()
        model["schema"]["Sales"]["Amount"] = "decimal"
        for row, amount in zip(case["tables"]["Sales"], [0.1, 0.3, 0.2], strict=True):
            row["Amount"] = amount
        with NativeSession() as session:
            self.assertEqual(values(session, pair(spec, model, case, "[Booking]")), [0.3, 0.3])
            comparison = "IF([Booking] == CURRENCY(0.3), 1, 0)"
            self.assertEqual(values(session, pair(spec, model, case, comparison)), [1, 1])
            case["tables"]["Sales"][1]["Amount"] = 0.00001
            with self.assertRaisesRegex(RuntimeError, "currency domain"):
                session.evaluate(pair(spec, model, case))
