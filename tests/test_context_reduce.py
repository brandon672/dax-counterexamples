"""Joint reduction with scripted observations and the real input contracts."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

from axiom_cases import cases
import context_axioms as laws
from context_native import expected_value, validate_case
from context_reduce import components, failure_signature, minimize_context, restrict, size
from context_search import classify
from daxlab import input_hash


def example(tid, name):
    return next(c for c in cases(tid, "synthetic") if c["axiom"] == name)


ERROR = object()


def run_case(tid, case, observations, *, differential=False):
    def evaluator(task, expression, current, evaluate, *, calibrate):
        validate_case(task, current)
        law = laws.prepare(task, current)
        sides = ("left", "right") if law.name in laws.PAIRS else ("a", "b", "union")
        cells = []
        for side, value in zip(sides, observations(current), strict=True):
            cell = {"actual": None if value is ERROR else value, "error": value is ERROR}
            if calibrate:
                cell["expected"] = expected_value(task, current, side)
            cells.append(cell)
        return dict(classify(law, cells, calibrate=calibrate), axiom=law.name,
                    weights=list(law.weights), cells=cells)

    with patch("context_reduce.evaluate_axiom", evaluator):
        return minimize_context(tid, "example", case, None, calibrate=differential)


class JointReductionTests(unittest.TestCase):
    def certificate(self, original, result):
        trace = result["trace"]
        self.assertEqual(restrict(original, trace["minimal"]), result["case"])
        self.assertEqual(failure_signature(result["after"]), failure_signature(result["before"]))
        self.assertEqual(failure_signature(result["after"]), result["signature"])
        self.assertTrue(trace["one_minimal"])
        self.assertEqual([p["removed"] for p in trace["certificate"]], components(result["case"]))
        reasons = {}
        for p in trace["certificate"]:
            deleted = p["removed"]
            self.assertFalse(p["matches"])
            self.assertEqual(p["remaining"], [k for k in trace["minimal"] if k != deleted])
            trial = trace["evaluations"][p["evaluation"]]
            self.assertEqual(trial["remaining"], p["remaining"])
            self.assertFalse(trial["verdict"]["matches"])
            reasons[deleted] = trial["verdict"]["reason"]
        return reasons

    def test_date_partition_reduces_facts_reports_and_all_three_selections(self):
        case = example("08", laws.WEIGHTED)
        snapshot = deepcopy(case)
        def observed(_):
            return (2, 4, 10)

        result = run_case("08", case, observed)
        self.assertEqual(case, snapshot)
        final = result["case"]
        self.assertEqual(size(final), {"rows": 6, "entities": 1, "dates": 2})
        self.assertEqual(len(final["tables"]["Reports"]), 4)
        self.assertEqual(len(final["tables"]["Sales"]), 2)
        for side in ("a", "b", "union"):
            self.assertEqual(final[side]["entities"], ["Flint"])
        self.assertEqual(final["union"]["dates"], final["a"]["dates"] + final["b"]["dates"])
        for table in ("D", "E"):
            self.assertEqual(final["tables"][table], case["tables"][table])
        self.assertEqual(result["signature"]["kind"], "above")
        self.certificate(case, result)
        replay = run_case("08", json.loads(json.dumps(case, sort_keys=True)), observed)
        self.assertEqual(input_hash(replay), input_hash(result))

    def test_mandatory_status_rows_cannot_be_orphaned(self):
        case = example("10", laws.ADD)
        result = run_case("10", case, lambda c: (1, 1, 3))
        reasons = self.certificate(case, result)
        statuses = [key for key in reasons if key.startswith("TradingStatus ")]
        self.assertEqual(len(statuses), 4)
        self.assertTrue(all(reasons[k] == "contract_precondition_lost" for k in statuses))
        self.assertEqual(result["case"]["tables"]["Sales"], [])

    def test_partition_cannot_turn_into_runtime_error_or_opposite_inequality(self):
        case = example("07", laws.COUNT)

        def observed(current):
            line_ids = {r["LineID"] for r in current["tables"]["Sales"]}
            if 1 not in line_ids:
                return (ERROR, 1, 0)
            return (1, 1, 0 if 2 in line_ids else 3)

        result = run_case("07", case, observed)
        self.assertEqual(size(result["case"]), {"rows": 2, "entities": 2, "dates": 1})
        reasons = self.certificate(case, result)
        self.assertEqual(result["signature"]["kind"], "below_partition")
        self.assertEqual(reasons["Sales LineID=1"], "runtime_error")
        self.assertEqual(reasons["Sales LineID=2"], "changed_failure_signature")
        self.assertEqual(result["case"]["a"]["dates"], result["case"]["union"]["dates"])
        self.assertEqual(result["case"]["b"]["dates"], result["case"]["union"]["dates"])

    def test_shared_edits_and_individual_injected_row(self):
        for tid, law, table, minimal in (("04", laws.SPLIT, "Sales", 2),
                                         ("02", laws.IRRELEVANT, "Payments", 1)):
            case = example(tid, law)
            result = run_case(tid, case, lambda c: tuple(len(c[k][table]) for k in ("tables", "right_tables")))
            final = result["case"]
            self.assertEqual(size(final), {"rows": minimal, "entities": 1, "dates": 1})
            self.assertEqual(len(final["tables"][table]), minimal - 1)
            self.assertEqual(final["right_tables"][table][-1], case["right_tables"][table][-1])
            self.assertEqual(len(result["after"]["cells"]), 2)
            self.certificate(case, result)

    def test_oracle_only_hit_preserves_coordinates_and_direction(self):
        case = example("03", laws.IDLE)
        result = run_case("03", case, lambda c: (0, 0), differential=True)
        self.assertEqual(result["signature"]["directions"], ["under", "under"])
        self.assertEqual(result["after"]["state"], "oracle_only_discrepancy")
        self.assertEqual(size(result["case"]), {"rows": 1, "entities": 2, "dates": 1})
        self.certificate(case, result)
        with self.assertRaisesRegex(ValueError, "semantic violation"):
            run_case("03", case, lambda c: (0, 0))

    def test_blank_side_is_part_of_the_signature(self):
        case = example("03", laws.COUNT)

        def observed(current):
            return (None, 2, 2) if current["tables"]["Sales"] else (2, None, 2)

        result = run_case("03", case, observed)
        self.assertEqual(result["signature"]["sides"], [0])
        self.assertEqual(size(result["case"])["rows"], 1)
        self.assertIn("changed_failure_signature", self.certificate(case, result).values())

    def test_invalid_start_and_infrastructure_errors_are_not_counterexamples(self):
        case = example("03", laws.COUNT)
        with self.assertRaisesRegex(ValueError, "semantic violation"):
            run_case("03", case, lambda c: (ERROR, 0, 1))

        def interrupted(current):
            if current != case:
                raise ValueError("Missing native receipt")
            return (1, 1, 0)

        with self.assertRaisesRegex(ValueError, "Missing native receipt"):
            run_case("03", case, interrupted)
