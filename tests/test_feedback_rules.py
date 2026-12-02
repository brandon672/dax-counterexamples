"""Regression checks for lexical and schema boundaries of the offline DAX feedback."""
import unittest

if not __package__:
    import _checkout

from feedback_rules import analyze


SCHEMA = {"Sales": {"CustomerID": "string", "OrderDate": "dateTime"},
          "D": {"Date": "dateTime"}, "Returns": {"CustomerID": "string"}}


class FeedbackRulesTests(unittest.TestCase):
    def test_missing_names_are_localized_without_guessing_ambiguous_replacements(self):
        result = analyze("SUMX(Unknown, Unknown[Date] + 'D'[CustomerID] + 'D'[Missing])", SCHEMA)
        self.assertEqual([(r["code"], r["token"]) for r in result], [
            ("UNKNOWN_TABLE", "Unknown[Date]"),
            ("UNKNOWN_COLUMN", "'D'[CustomerID]"), ("UNKNOWN_COLUMN", "'D'[Missing]")])
        self.assertIn("'D'[Date]", result[0]["message"])
        self.assertNotIn("仅见于", result[1]["message"])
        self.assertNotIn("仅见于", result[2]["message"])

    def test_comments_strings_quoted_names_and_unqualified_references(self):
        schema = {"Retail's Sales": {"Gross]Amount": "int64"}}
        formula = '''
        VAR msg = "DISTINCTCOUNT(FILTER(Bad[Col])) ""GROUP BY"""
        /* Missing[Foo] */ // Nonexistent[Anything]
        -- COUNTROWS(Else[Bad])
        RETURN [Some Measure] + 'Retail''s Sales'[Gross]]Amount]
        '''
        self.assertEqual(analyze(formula, schema), [])
        self.assertEqual(analyze("SUM('group by'[Total])", {"group by": {"Total": "int64"}}), [])
        self.assertEqual(analyze("NOT [Flag] || [Order]", SCHEMA), [])
        self.assertEqual(analyze("SUM(Sales[Unfinished", SCHEMA), [])

    def test_table_variables_and_named_virtual_columns_are_unresolved(self):
        self.assertEqual(analyze(
            """VAR Reduced = SELECTCOLUMNS(Sales, "Key", Sales[CustomerID])
               RETURN COUNTROWS(FILTER(Reduced, Reduced[Key] = "foo"))""", SCHEMA), [])
        self.assertEqual(analyze(
            """SUMX(ADDCOLUMNS(Sales, "Aux[Value]", 1), Aux[Value])""", SCHEMA), [])

    def test_direct_filter_argument_and_dangling_filter_are_different(self):
        nested = analyze("DISTINCTCOUNT ( FILTER ('Sales', Sales[CustomerID] <> \"\") )", SCHEMA)
        self.assertEqual([r["code"] for r in nested], ["DISTINCTCOUNT_TABLE_ARGUMENT"])
        dangling = analyze("DISTINCTCOUNT(Sales[CustomerID]) /* inline */ FILTER Sales[CustomerID]", SCHEMA)
        self.assertEqual([r["code"] for r in dangling], ["DANGLING_FILTER"])
        valid = "CALCULATE(DISTINCTCOUNT(Sales[CustomerID]), FILTER(Sales, Sales[CustomerID] <> \"\"))"
        self.assertEqual(analyze(valid, SCHEMA), [])

    def test_token_boundaries_repeated_references_and_dax_function_names(self):
        self.assertEqual(analyze("GROUPBY(Sales, Sales[CustomerID])", SCHEMA), [])
        self.assertEqual([r["code"] for r in analyze("Orders[Id] IN GROUP /* syntax */ BY (Sales)", SCHEMA)],
                         ["UNKNOWN_TABLE", "SQL_GROUP_BY"])
        repeats = analyze("bad[Date] + bad[date] + BAD[Date] + 'd'[date]", SCHEMA)
        self.assertEqual(len(repeats), 1)
        self.assertEqual(repeats[0]["token"], "bad[Date]")
