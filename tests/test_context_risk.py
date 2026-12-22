"""The scoring boundary is physical metadata, never a study record or its answers."""
import ast
import inspect
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

import context_risk as risk
import context_search
from context_native import schema_contract
from context_risk import (AXIS_FAMILIES, DATE, EMPTY, ENTITY, FAMILIES, GRAIN, IDLE,
                          IDLE_DATE, IDLE_ENTITY, WINDOW, prioritize)


def model():
    return {
        "schema": {"Branch": {"Code": "string", "Region": "string"},
                   "Time axis": {"Day": "dateTime"},
                   "Entries": {"Location": "string", "Posted": "dateTime", "Amount": "int64"}},
        "measure_table": "Entries",
        "axes": [("Time axis", "Day"), ("Branch", "Code")],
        "relationships": [
            dict(fromTable="Entries", fromColumn="Location", toTable="Branch", toColumn="Code",
                 active=True, crossFilteringBehavior="oneDirection"),
            dict(fromTable="Entries", fromColumn="Posted", toTable="Time axis", toColumn="Day",
                 active=True, crossFilteringBehavior="oneDirection")],
    }


def risks(expression, contract=None):
    results = prioritize(model() if contract is None else contract, expression)
    return {row["family"]: row for row in results}


def reasons(expression, family, contract=None):
    return " ".join(risks(expression, contract)[family]["reasons"])


class RiskBoundaryTests(unittest.TestCase):
    def test_signature_ast_and_dependencies_exclude_question_identity(self):
        signature = inspect.signature(prioritize)
        self.assertEqual(list(signature.parameters), ["schema_contract", "expression", "families"])
        self.assertIsNone(signature.parameters["families"].default)
        tree = ast.parse(inspect.getsource(risk))
        allowed = {"collections", "dataclasses", "re", "feedback_rules"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertNotRegex(node.value, r"(?<!\w)(?:0[1-9]|10)(?!\w)")
                self.assertNotIn(node.value.lower(), {"task_id", "title", "task", "prompt", "ledgers",
                                                      "reference", "control", "sales", "snapshots"})
            if isinstance(node, (ast.Name, ast.arg, ast.Attribute)):
                name = getattr(node, "id", getattr(node, "arg", getattr(node, "attr", "")))
                self.assertNotIn(name, {"task_id", "task_title", "open", "eval", "exec", "__import__", "hash"})
            if isinstance(node, ast.ImportFrom):
                self.assertIn(node.module, allowed)
                if node.module == "feedback_rules":
                    self.assertEqual({n.name for n in node.names}, {"LEXEMES", "_name", "_ref"})
            if isinstance(node, ast.Import):
                self.assertTrue({n.name for n in node.names} <= allowed)
        self.assertNotIn("task_id", inspect.getsource(risk))

    def test_no_side_channels_or_study_records_at_analyzer_boundary(self):
        with self.assertRaises(ValueError):
            prioritize("07", "1")
        for field in ("task_id", "name", "prompt", "reference", "ledgers", "control"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                prioritize({**model(), field: "decoy"}, "1")
        with patch.object(context_search, "prioritize", wraps=prioritize) as observed:
            for tid in ("01", "03", "07"):
                context_search.ordered_catalog(tid, "1", 42)
                contract, expr = observed.call_args.args
                self.assertEqual(expr, "1")
                self.assertEqual(set(contract), {"schema", "axes", "measure_table", "relationships"})
                self.assertEqual(contract, schema_contract(tid))
                self.assertFalse(observed.call_args.kwargs)

    def test_renaming_every_physical_identifier_preserves_scores(self):
        expr = ("VAR x=VALUES(Branch[Code]) RETURN SUMX(x, CALCULATE(SUM(Entries[Amount]),"
                " Entries[Posted] < MIN('Time axis'[Day]), ALL(Branch)))")
        original = model()
        names = {"Entries": "F", "Time axis": "X", "Branch": "Geo", "Amount": "Units", "Code": "Symbol",
                 "Day": "When", "Location": "Point", "Posted": "Event", "Region": "District"}
        renamed = {"measure_table": "F",
                   "schema": {names[t]: {names[c]: kind for c, kind in cols.items()}
                              for t, cols in original["schema"].items()},
                   "axes": [(names[t], names[c]) for t, c in original["axes"]],
                   "relationships": [{k: names.get(v, v) for k, v in r.items()}
                                     for r in original["relationships"]]}
        rewritten = expr
        for old, new in names.items():
            rewritten = rewritten.replace(old, new)
        scores = lambda out: [(r["family"], r["score"]) for r in out]
        self.assertEqual(scores(prioritize(original, expr)), scores(prioritize(renamed, rewritten)))

    def test_subset_is_stable_and_never_changes_the_score(self):
        requested = [ENTITY, IDLE, DATE, GRAIN, IDLE]
        expr = "HASONEVALUE(Branch[Code])"
        selected = prioritize(model(), expr, requested)
        self.assertEqual([x["family"] for x in selected], [ENTITY, IDLE, DATE, GRAIN])
        self.assertEqual(selected, [risks(expr)[x["family"]] for x in selected])
        self.assertEqual(prioritize(model(), expr, []), [])
        self.assertEqual(len(requested), 5)
        self.assertEqual(set(risks("1")), set(FAMILIES))


class StructuralRiskTests(unittest.TestCase):
    def test_only_the_read_axis_receives_idle_membership_risk(self):
        schema = model()
        for fn, strength in (("VALUES", 1), ("HASONEVALUE", 3), ("SELECTEDVALUE", 3)):
            for field, family, other in (("Branch[Code]", IDLE_ENTITY, IDLE_DATE),
                                         ("'Time axis'[Day]", IDLE_DATE, IDLE_ENTITY)):
                expr = f"VAR x = {fn}({field}) RETURN x"
                out = {r["family"]: r for r in prioritize(schema, expr, AXIS_FAMILIES)}
                self.assertEqual(out[family]["score"], strength)
                self.assertEqual(out[other]["score"], 0)
                self.assertFalse(out[other]["reasons"])

    def test_idle_hints_split_by_type_with_independent_maxima_and_legacy_union(self):
        expr = """VAR cutoff = MAX('Time axis'[Day])
            VAR members = VALUES(Branch[Code]) // SELECTEDVALUE(Branch[Code])
            RETURN IF(cutoff, COUNTROWS(members))"""
        for swap in (False, True):
            schema = model()
            if swap:
                schema["schema"]["Branch"]["Code"] = "datetime"
                schema["schema"]["Time axis"]["Day"] = "string"
            out = {r["family"]: r for r in prioritize(schema, expr, [IDLE, *AXIS_FAMILIES])}
            self.assertEqual(out[IDLE_ENTITY]["score"], 0 if swap else 1)
            self.assertEqual(out[IDLE_DATE]["score"], 1 if swap else 3)
            self.assertEqual(out[IDLE], risks(expr, schema)[IDLE])
            self.assertEqual(set(out[IDLE]["reasons"]),
                             set(out[IDLE_ENTITY]["reasons"] + out[IDLE_DATE]["reasons"]))
            if not swap:
                self.assertIn("calendar", " ".join(out[IDLE_DATE]["reasons"]))
                self.assertNotIn("calendar", " ".join(out[IDLE_ENTITY]["reasons"]))

    def test_external_axis_membership_and_quoted_names(self):
        wrapped = """VAR branchKey =
            SeLeCtEdVaLuE ( /* context */ 'branch' [Code], IF(TRUE(), "unknown", "N/A") )
            RETURN COUNTROWS(FILTER(ALL(Entries), Entries[Location] = branchKey))"""
        self.assertEqual(risks(wrapped)[IDLE]["score"], 3)
        self.assertIn("SELECTEDVALUE", reasons(wrapped, ENTITY))
        self.assertEqual(risks("VALUES('Time axis'[Day])")[DATE]["score"], 1)
        self.assertEqual(risks("HASONEVALUE('Time axis'[Day])")[DATE]["score"], 3)
        self.assertEqual(risks("HASONEVALUE(Branch[Region])")[IDLE]["score"], 0)
        contract = model()
        contract["schema"]["O'Brien"] = {"K]ey": "string"}
        contract["axes"].append(("O'Brien", "K]ey"))
        self.assertEqual(risks("SELECTEDVALUE('O''Brien'[K]]ey])", contract)[ENTITY]["score"], 3)

    def test_only_complete_calls_with_physical_arguments(self):
        decoys = [
            'VAR note = "A ""SELECTEDVALUE(Branch[Code])"" call" RETURN note',
            "// SELECTEDVALUE(Branch[Code])\n-- HASONEVALUE(Branch[Code])\n1",
            "/* SELECTEDVALUE(Branch[Code]) */ [SELECTEDVALUE(Branch[Code]])]",
            "SELECTEDVALUE('Else'[Code], Branch[Code])", "SELECTEDVALUE(Branch[Code]",
            "VAR SELECTEDVALUE = 1 RETURN SELECTEDVALUE", "HASONEVALUE(Branch[Code] + 1)",
            "NOTSELECTEDVALUE(Branch[Code])", "SELECTEDVALUE(Branch[Code]]x])",
        ]
        for expr in decoys:
            with self.subTest(expr=expr):
                self.assertFalse(any(row["score"] for row in prioritize(model(), expr)))

    def test_deeply_grouped_expressions_do_not_depend_on_python_recursion_limit(self):
        deep = "(" * 1500 + "SUM(Entries[Amount])" + ")" * 1500
        self.assertEqual(risks(deep), risks("SUM(Entries[Amount])"))

    def test_date_anchors_follow_types_and_relationship_roles(self):
        for fn in ("MIN", "MAX", "LASTDATE", "FIRSTDATE"):
            with self.subTest(fn=fn):
                expr = f"VAR a={fn}('Time axis'[Day]) RETURN a"
                self.assertIn("calendar", reasons(expr, IDLE))
                self.assertEqual(risks(expr)[IDLE]["score"], 3)
                obs = f"{fn}('Entries'[Posted])"
                self.assertIn("fact date", reasons(obs, ENTITY))
                self.assertEqual(risks(obs)[IDLE]["score"], 0)
                self.assertEqual(risks(f"{fn}(Entries[Amount])")[DATE]["score"], 0)
        self.assertEqual(risks("MAX(Entries[Posted],1)")[ENTITY]["score"], 0)

    def test_blank_guards_follow_values_not_siblings_or_unrelated_predicates(self):
        for agg in ("COUNTROWS(Entries)", "DISTINCTCOUNT(Entries[Location])", "SUM(Entries[Amount])",
                    "AVERAGEX(Entries,Entries[Amount])", "MAXX(Entries,Entries[Amount])"):
            with self.subTest(agg=agg):
                self.assertEqual(risks(agg)[EMPTY]["score"], 2)
                for expr, hint in [(f"VAR x={agg} RETURN IF(ISBLANK(x),0,x)", "IF(ISBLANK"),
                                   (f"COALESCE(CALCULATE({agg}, Entries[Amount]>0),0)", "COALESCE"),
                                   (f"VAR x={agg} RETURN IF(TRUE(),x,x) + 0", "+ 0")]:
                    self.assertEqual(risks(expr)[EMPTY]["score"], 1)
                    self.assertIn(hint, reasons(expr, EMPTY))
                for expr in (f"{agg}+0.5", f"COALESCE(1,0)+{agg}", f"IF(ISBLANK(1),0,{agg})"):
                    self.assertEqual(risks(expr)[EMPTY]["score"], 2)
        nested = "COALESCE(COUNTROWS(FILTER(Entries,CALCULATE(COUNTROWS(Entries))>0)),0)"
        self.assertIn("no local BLANK guard", reasons(nested, EMPTY))
        self.assertIn("COALESCE", reasons(nested, EMPTY))
        self.assertEqual(risks("IF(ISBLANK(SUM('Entries'[Amount])),0,SUM(Entries[amount]))")[EMPTY]["score"], 1)

    def test_local_aggregate_blank_check_is_a_different_signal(self):
        for fn in ("MIN", "MAX"):
            direct = f"IF(ISBLANK({fn}('Entries'[Location])), 0, COUNTROWS(Entries))"
            indirect = f"VAR id={fn}(Entries[Location]) RETURN IF(ISBLANK(id),0,COUNTROWS(Entries))"
            self.assertEqual(risks(direct), risks(indirect))
            self.assertEqual(risks(direct)[EMPTY]["score"], 3)
            self.assertIn("no local BLANK guard", reasons(direct, EMPTY))
            partial = indirect.replace(" RETURN", ' & "test" RETURN')
            self.assertLess(risks(partial)[EMPTY]["score"], 3)

    def test_scope_of_calculation_filters_is_explicit(self):
        for fn in ("ALL", "ALLEXCEPT", "ALLSELECTED", "REMOVEFILTERS", "KEEPFILTERS"):
            arg = "Branch, Branch[Code]" if fn == "ALLEXCEPT" else "Branch[Code]"
            expr = f"CALCULATE(SUM(Entries[Amount]),{fn}({arg}))"
            self.assertIn(fn, reasons(expr, ENTITY))
            self.assertIn("'Branch'[Code]", reasons(expr, WINDOW))
            self.assertFalse(reasons(expr, DATE))
        nested = "VAR f=KEEPFILTERS(ALLSELECTED('Time axis'[Day])) RETURN CALCULATETABLE(Entries,f)"
        self.assertIn("KEEPFILTERS", reasons(nested, DATE))
        self.assertIn("ALLSELECTED", reasons(nested, DATE))
        self.assertFalse(reasons("COUNTROWS(ALL(Branch))", WINDOW))
        self.assertIn("all filters", reasons("CALCULATE(1,REMOVEFILTERS())", WINDOW))

    def test_iterators_preserve_the_grain_across_aliases_and_inner_scopes(self):
        for fn in ("SUMX", "AVERAGEX", "MAXX"):
            for scope, family in (("VALUES(Branch[Code])", ENTITY), ("VALUES('Time axis'[Day])", DATE),
                                  ("Entries", GRAIN)):
                expr = (f'VAR domain={scope} VAR v=FILTER(ADDCOLUMNS(domain,"v",1),TRUE()) '
                        f"RETURN {fn}(v; VAR domain = 1 RETURN domain)")
                self.assertEqual(risks(expr)[family]["score"], 3)
                self.assertIn(fn, reasons(expr, family))
        self.assertIn("fact rows", reasons("SUMX(RELATEDTABLE(Entries),1)", GRAIN))
        self.assertFalse(reasons("SUMX(VALUES(Branch[Region]),1)", DATE))

    def test_activation_must_match_the_actual_inactive_relationship(self):
        contract = model()
        contract["schema"]["Entries"]["Settled"] = "dateTime"
        self.assertIn("Multiple fact dates", reasons("1", WINDOW, contract))
        self.assertFalse(reasons("1", WINDOW))
        contract["relationships"].append(dict(contract["relationships"][1], fromColumn="Settled", active=False))
        unused = "CALCULATE(1,USERELATIONSHIP(Entries[Posted],'Time axis'[Day]))"
        self.assertEqual(risks(unused, contract)[WINDOW]["score"], 3)
        self.assertIn("no matching USERELATIONSHIP", reasons(unused, WINDOW, contract))
        matched = "CALCULATE(1,USERELATIONSHIP('Time axis'[Day],Entries[Settled]))"
        self.assertEqual(risks(matched, contract)[WINDOW]["score"], 2)
        self.assertIn("names the inactive path", reasons(matched, WINDOW, contract))
        self.assertIn("Competing foreign keys", reasons(matched, WINDOW, contract))
        self.assertNotIn("no matching USERELATIONSHIP", reasons(matched, WINDOW, contract))

    def test_direction_cross_table_predicates_and_relationship_calls(self):
        contract = model()
        contract["relationships"][0]["crossFilteringBehavior"] = "bothDirections"
        self.assertIn("bothDirections", reasons("1", WINDOW, contract))
        self.assertIn("Requested direction is BOTH", reasons(
            "CALCULATE(1,CROSSFILTER(Entries[Location],Branch[Code],BOTH))", WINDOW))
        self.assertIn("RELATED uses", reasons("RELATED(Branch[Code])", WINDOW))
        self.assertIn("RELATEDTABLE uses", reasons("COUNTROWS(RELATEDTABLE(Entries))", WINDOW))
        for expr in ("CALCULATE(1, Entries[Posted] = MAX('Time axis'[Day]))",
                     "CALCULATETABLE(Entries, Branch[Region] = 1)",
                     "CALCULATE(1,KEEPFILTERS(Entries[Posted] = MAX('Time axis'[Day])))",
                     "FILTER(Entries, Entries[Location] = Branch[Code])"):
            self.assertIn("cross-table filter", reasons(expr, WINDOW))
        self.assertNotIn("cross-table filter", reasons("CALCULATE(1, Entries[Amount] > 0)", WINDOW))
