"""Deterministic proofs over a fixed slicer and a grouped query."""
from copy import deepcopy
import json
import unittest

if not __package__:
    import _checkout

from shape_reduce import components, failure_signature, minimize, restrict


SPEC = {"keys": {"Sales": "ID", "Credits": "Key"}}
FIELDS = [["Store", "Region"], ["Store", "Name"], ["Calendar", "Day"]]


def level(index, value):
    table, column = FIELDS[index]
    return dict(table=table, column=column, rolled=value is None, value=value)


def fixture():
    return dict(
        tables={"Sales": [dict(ID=1, Store="A", Day="Mon"), dict(ID=2, Store="B", Day="Tue")],
                "Credits": [dict(Key=1, Store="A", Day="Mon")],
                "Store": [dict(Name="A", Region="North"), dict(Name="B", Region="South")],
                "Calendar": [dict(Day="Mon"), dict(Day="Tue")]},
        selection=dict(entities=["A", "B"], dates=["Mon", "Tue"]),
        axiom="grouping_invariance", groups=[level(1, "A"), level(2, "Mon")])


def validate(case):
    if not case["groups"] or not all(case["selection"].values()):
        raise ValueError("Empty selection or matrix.")
    if case["axiom"] == "hierarchy_rollup_consistency" and len(case["groups"]) < 2:
        raise ValueError("A hierarchy needs two levels.")
    if "A" not in case["selection"]["entities"] or "Mon" not in case["selection"]["dates"]:
        raise ValueError("Missing the target row.")


def observation(case, values=(100, 200)):
    rows = {t: [r[key] for r in case["tables"][t] if r["Store"] == "A" and r["Day"] == "Mon"]
            for t, key in SPEC["keys"].items()}
    cells = []
    for side in range(2):
        fields = case["groups"] if side else []
        cells.append(dict(actual=values[side], error=False, visible_by_table=deepcopy(rows),
                          members=dict(entities=["A"], dates=["Mon"]), fields=FIELDS,
                          scope=[level(i, v) in fields for i, v in enumerate(("North", "A", "Mon"))],
                          rolled=[level(i, None) in fields for i in range(3)], one=[True]*3,
                          shape="matrix" if side else "slicer", selection=case["selection"]))
    return dict(axiom=case["axiom"], cells=cells,
                state="metamorphic_violation" if values[0] != values[1] else "self_consistent")


class ShapeReductionTests(unittest.TestCase):
    def certificate(self, result):
        trace = result["trace"]
        self.assertTrue(trace["one_minimal"])
        self.assertEqual(trace["minimal"], components(SPEC, result["case"]))
        self.assertEqual(trace["minimal"], [row["removed"] for row in trace["certificate"]])
        reasons = {}
        for row in trace["certificate"]:
            verdict = trace["evaluations"][row["evaluation"]]["verdict"]
            self.assertFalse(verdict["matches"])
            self.assertFalse(row["matches"])
            self.assertEqual(row["remaining"], [k for k in trace["minimal"] if k != row["removed"]])
            reasons[row["removed"]] = verdict["reason"]
        return reasons

    def test_joint_scope_can_drop_a_redundant_field_and_an_independent_fact(self):
        case = fixture()
        old = deepcopy(case)

        def measure(item):
            keys = {r["ID"] for r in item["tables"]["Sales"]}
            bad = 1 in keys and level(1, "A") in item["groups"]
            return observation(item, (100, 200 if bad else 100))

        result = minimize(SPEC, case, validate, measure)
        self.assertEqual(case, old)
        self.assertEqual(result["case"]["tables"]["Store"], case["tables"]["Store"])
        self.assertEqual(result["case"]["tables"]["Credits"], [])
        self.assertEqual(result["case"]["groups"], [level(1, "A")])
        reasons = self.certificate(result)
        self.assertEqual(set(reasons), {"row Sales [ID]=1", "group Store[Name]", "entities A", "dates Mon"})
        self.assertEqual(reasons["row Sales [ID]=1"], "self_consistent")
        self.assertEqual(reasons["group Store[Name]"], "contract_precondition_lost")
        self.assertEqual(minimize(SPEC, json.loads(json.dumps(case, sort_keys=True)), validate, measure), result)

    def test_subtotal_cannot_become_a_leaf_or_a_grand_total(self):
        case = dict(fixture(), axiom="subtotal_consistency", groups=[level(1, "A"), level(2, None)])
        result = minimize(SPEC, case, validate, observation)
        self.assertEqual(result["case"]["groups"], case["groups"])
        reasons = self.certificate(result)
        for group in ("group Store[Name]", "group Calendar[Day]"):
            self.assertEqual(reasons[group], "changed_failure_signature")

    def test_hierarchy_retains_a_parent_and_the_rolled_child(self):
        case = dict(fixture(), axiom="hierarchy_rollup_consistency", groups=[level(0, "North"), level(1, None)])
        result = minimize(SPEC, case, validate, observation)
        self.assertEqual(result["signature"]["scoped"], ["Store[Region]"])
        self.assertEqual(result["signature"]["rolled"], ["Store[Name]"])
        reasons = self.certificate(result)
        self.assertEqual(reasons["group Store[Region]"], "contract_precondition_lost")
        self.assertEqual(reasons["group Store[Name]"], "contract_precondition_lost")

    def test_grand_total_must_keep_at_least_one_rollup_flag(self):
        case = dict(fixture(), axiom="subtotal_consistency", groups=[level(1, None), level(2, None)])
        result = minimize(SPEC, case, validate, observation)
        self.assertEqual(len(result["case"]["groups"]), 1)
        self.assertTrue(any(result["after"]["cells"][1]["rolled"]))
        self.certificate(result)
        ungrouped = restrict(SPEC, case, [k for k in components(SPEC, case) if not k.startswith("group ")])
        self.assertIsNone(failure_signature(observation(ungrouped)))

    def test_missing_facts_visibility_or_effective_members_destroy_comparability(self):
        case = fixture()
        for field, value in (("visible_by_table", {"Sales": [4], "Credits": [1]}),
                             ("members", dict(entities=["B"], dates=["Mon"])), ("error", True)):
            result = observation(case)
            result["cells"][1][field] = value
            self.assertIsNone(failure_signature(result))
        for field, value in (("visible_by_table", {"Sales": [], "Credits": []}),
                             ("members", dict(entities=[], dates=["Mon"]))):
            result = observation(case)
            for side in result["cells"]:
                side[field] = value
            self.assertIsNone(failure_signature(result))

    def test_opposite_direction_different_law_blank_and_error_do_not_count(self):
        for replacement in ("decrease", "blank", "runtime_error", "other_law"):
            def measure(case):
                if case["tables"]["Credits"]:
                    return observation(case)
                result = observation(case, dict(decrease=(2, 1), blank=(1, None)).get(replacement, (1, 2)))
                if replacement == "other_law":
                    result["axiom"] = "subtotal_consistency"
                if replacement == "runtime_error":
                    result["state"] = "runtime_error"
                    result["cells"][1].update(error=True, actual=None)
                return result

            reasons = self.certificate(minimize(SPEC, fixture(), validate, measure))
            self.assertEqual(reasons["row Credits [Key]=1"],
                             "runtime_error" if replacement == "runtime_error" else "changed_failure_signature")
        self.assertNotEqual(failure_signature(observation(fixture(), (None, 0))),
                            failure_signature(observation(fixture(), (0, None))))

    def test_missing_receipt_aborts_the_proof(self):
        case = fixture()

        def interrupted(item):
            if item != case:
                raise ValueError("Missing receipt.")
            return observation(item)

        with self.assertRaisesRegex(ValueError, "Missing receipt"):
            minimize(SPEC, case, validate, interrupted)
