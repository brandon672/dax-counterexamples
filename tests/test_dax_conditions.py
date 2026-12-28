"""Boundary cases for the exploratory, input-only DAX condition scan."""
import json
import unittest

if not __package__:
    import _checkout

import dax_conditions as dc


MODEL = {
    "schema": {
        "Sales": {"Status": "string", "Amount": "double", "Buyer": "string", "Day": "dateTime"},
        "E": {"Entity": "string"},
        "D": {"Date": "dateTime"},
        "O'Brien": {"Tag]Code": "string"},
    },
    "measure_table": "Sales",
    "axes": [("E", "Entity"), ("D", "Date")],
    "relationships": [],
}


def scan(expression):
    return dc.analyze(MODEL, expression)


class ConditionTests(unittest.TestCase):
    def test_nested_filter_scope_and_comment_like_strings(self):
        result = scan('''
            -- FILTER(Sales, Sales[Status] = "Unpaid")
            VAR StatusKey = "A""P // /*(,)"
            VAR RowsFound = COUNTROWS(FILTER('Sales', // Sales[Amount] < 0
                sales[status] = StatusKey && /* x > 0 */ 'Sales'[Amount] > 10000))
            RETURN IF(HASONEVALUE(E[Entity]), RowsFound + 0, 0)''')
        self.assertEqual(result["unsupported"], [])
        self.assertEqual(result["predicate"], {"and": [0, 1]})
        self.assertEqual(result["atoms"][0]["values"], ['A"P // /*(,)'])
        self.assertEqual(result["atoms"][1]["text"], "Sales[Amount] > 10000")
        self.assertEqual(json.loads(json.dumps(result)), result)

    def test_escaped_identifiers_and_unreachable_var(self):
        result = scan("""VAR unused = FILTER(Sales, Sales[Status]="Ignored")
                         RETURN CALCULATE([Measure], 'O''Brien'[Tag]]Code] = "Actual")""")
        self.assertEqual(result["atoms"], [dict(table="O'Brien", column="Tag]Code", op="=",
                                                values=["Actual"], text="""'O''Brien'[Tag]]Code] = "Actual" """.strip())])

    def test_range_aliases_and_reversed_comparison(self):
        result = scan("""
            VAR n = -2.5 VAR cutoff = n
            RETURN CALCULATE(SUM(Sales[Amount]),
                KEEPFILTERS(cutoff <= Sales[Amount]), Sales[Amount] < 1.5E4)""")
        lo, hi = result["atoms"]
        self.assertEqual((lo["op"], lo["values"], hi["values"]), (">=", [-2.5], [15000]))
        matches = [dc.evaluate(result["predicate"], [dc.test(a, v) for a in (lo, hi)])
                   for v in (-3, -2.5, 0, 15000)]
        self.assertEqual(matches, [False, True, True, False])

    def test_nested_not_in_and_boolean_precedence(self):
        result = scan('''VAR states = {"Open", "A""B"}
            RETURN FILTER(Sales, Sales[Status] IN states ||
                   NOT ISBLANK(Sales[Buyer]) && NOT(Sales[Amount] == 0))''')
        self.assertEqual(result["predicate"], {"or": [0, {"and": [{"not": 1}, {"not": 2}]}]})
        status, buyer, amount = result["atoms"]
        self.assertTrue(dc.test(status, 'a"b'))
        self.assertFalse(dc.test(status, None))
        self.assertTrue(dc.test(buyer, None))
        self.assertFalse(dc.test(amount, None))
        self.assertFalse(dc.evaluate(result["predicate"], [False, False, True]))
        self.assertTrue(dc.evaluate(result["predicate"], [False, False, False]))
        self.assertIsNone(dc.evaluate(result["predicate"], [False, False, None]))
        self.assertTrue(dc.evaluate(result["predicate"], [True, None, None]))

    def test_date_literals_and_date_constructor(self):
        result = scan('''VAR startDate = DATE(2026,7,1)
            RETURN FILTER(Sales, AND(Sales[Day] >= startDate,
                                      Sales[Day] < dt"2026-09-01T00:00:00"))''')
        lower, upper = result["atoms"]
        self.assertEqual((lower["values"], upper["values"]), (["2026-07-01"], ["2026-09-01"]))
        self.assertTrue(dc.test(lower, "2026-07-01"))
        self.assertFalse(dc.test(upper, "2026-09-01"))

    def test_unknown_and_partial_conditions(self):
        for bad in ("Sales[Amount] > [Target]", "Sales[Day] > TODAY()",
                    "Sales[Amount] = BLANK()", "Sales[Day] < DATE(2020,2,31)",
                    "Sales[Amount] = \"2000\"", "Sales[Day] > dt\"2025-01-01T12:30:00\"",
                    "Sales[Status] IN VALUES(Sales[Buyer])", "Sales[Amount] > 1e999999",
                    "Other[Unknown] = 3", "ISBLANK([Virtual])"):
            with self.subTest(bad=bad):
                result = scan(f'FILTER(Sales, Sales[Status] = "Paid" && {bad})')
                self.assertEqual(len(result["atoms"]), 1)
                self.assertIsNone(result["predicate"])
                self.assertTrue(result["unsupported"])

    def test_independent_or_cross_table_predicates_are_not_conjoined(self):
        for expr in (
            'CALCULATE([Amt], Sales[Status] = "Paid") + CALCULATE([Amt], Sales[Amount] > 0)',
            'CALCULATE([Amt], Sales[Status] = "Paid", E[Entity] = "A")',
            'COUNTROWS(FILTER(Sales, Sales[Status]="Paid" && [Enabled])) + '
            'COUNTROWS(FILTER(Sales, Sales[Amount]>0))',
        ):
            result = scan(expr)
            self.assertIsNone(result["predicate"])
            self.assertEqual(len(result["atoms"]), 2)
            self.assertTrue(result["unsupported"])

    def test_aggregate_guard_is_unknown_but_nested_filter_is_recognized(self):
        result = scan('IF(COUNTROWS(FILTER(Sales, Sales[Amount] > 20)) > 0, 1, 0)')
        self.assertTrue(result["unsupported"])
        self.assertEqual(len(result["atoms"]), 1)
        self.assertEqual(result["atoms"][0]["values"], [20])

    def test_strict_blank_unknown_coercion_and_constant(self):
        self.assertEqual(scan("NOT ISBLANK(Sales[Amount])")["predicate"], {"not": 0})
        self.assertEqual(scan("Sales[Amount] == BLANK()")["atoms"][0]["op"], "ISBLANK")
        self.assertIsNone(dc.test(scan("Sales[Amount] = 0")["atoms"][0], None))
        self.assertEqual(scan("42"), dict(atoms=[], predicate=None, unsupported=[]))

    def test_malformed_and_expanding_input_is_bounded(self):
        chain = "VAR z0 = 1 " + " ".join(f"VAR z{i+1} = z{i} + z{i}" for i in range(30))
        for expr in ('FILTER(Sales, Sales[Amount] > 1', 'Sales[Buyer] = "Unclosed',
                     'Sales[Buyer] = "Ok" /*', chain + " RETURN z30",
                     "(" * 1000 + "1" + ")" * 1000):
            self.assertTrue(scan(expr)["unsupported"])
