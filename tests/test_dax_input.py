"""Formula-bar and Tabular Editor input share the same expression boundary."""
import unittest

if not __package__:
    import _checkout

from dax_input import parse_measure


class MeasureInputTests(unittest.TestCase):
    def test_supported_headers_keep_the_complete_body(self):
        body = 'VAR x = SUM(Sales[Amount])\nRETURN IF(x = 0, "a=b", [Current] = x)'
        for header in ("Net Minutes", "[Net Minutes]", "'Work Logs'[Net Minutes]",
                       "Logs[Net Minutes]", "MEASURE 'Work Logs'[Net Minutes]",
                       "Define Measure Logs[Net Minutes]", "measure [Net Minutes]"):
            with self.subTest(header=header):
                self.assertEqual(parse_measure(f"{header} =\n  {body}  "), ("Net Minutes", body))

    def test_leading_comments_and_escaped_names(self):
        header = ("\ufeff-- old = x\r\n// [Other] = 9\n/* a = b\n[Fake] */\n"
                  "DEFINE /* note */ MEASURE 'It''s = fine'[A]]B = C] // assigned below\n")
        self.assertEqual(parse_measure(header + "= /* keep */ [Total] = 0"),
                         ("A]B = C", "/* keep */ [Total] = 0"))

    def test_bare_names(self):
        for name in ("Measure", "Measure Name", "Net Margin %", "Sales 2025", "复购客户"):
            with self.subTest(name=name):
                self.assertEqual(parse_measure(f"// comment\n{name}=1"), (name, "1"))

    def test_expressions_are_byte_for_byte_unchanged(self):
        for body in ("  SUM(Sales[Amount])\n", "//x=y\n  VaR x=1 RETURN x = 2",
                     "/* x = 0 */ VAR /* a */ amount = 9 RETURN amount",
                     "IF([Count] = 1, 2, 3)", "SUM('Work Logs'[Minutes]) = 0",
                     'CALCULATE([Net], Sales[Status] = "Paid")', '"abc=1" = "abc"',
                     "[Net] == 0", "'Work Logs'[Net] >= 0", "[A] + [B] = 0",
                     "([Net] = 0)", "NOT [Flag] = TRUE()", "1 = 1", "[A=B]"):
            with self.subTest(body=body):
                self.assertEqual(parse_measure(body), (None, body))

    def test_no_second_split_of_comparison_in_body(self):
        self.assertEqual(parse_measure("Flag = [Count] = 1"), ("Flag", "[Count] = 1"))

    def test_missing_expression(self):
        for text in ("Amount = ", "MEASURE T[Name] = -- pending\n/* later */"):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "expression"):
                parse_measure(text)


if __name__ == "__main__":
    unittest.main()
