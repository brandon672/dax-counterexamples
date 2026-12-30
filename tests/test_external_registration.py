"""Offline design checks with fabricated observations. No test model is required."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1] / "studies/external-validation"
sys.path.insert(0, str(HERE))
try:
    import registration as reg
    from registration import design as d
finally:
    sys.path.pop(0)

import pointwise
import probe_schema


def cells(*numbers):
    return [dict(actual=v, error=False) for v in numbers]


class Registration(unittest.TestCase):
    def setUp(self):
        self.spec = reg.toy()
        self.base = probe_schema.pool(self.spec, d.POOL_SEED)
        self.numeric = pointwise.Contract(required_numeric=True)

    def test_locked_metadata_only(self):
        with (patch("socket.socket.connect", side_effect=AssertionError),
              patch("subprocess.Popen", side_effect=AssertionError),
              patch("model_fidelity.import_model", side_effect=AssertionError)):
            lock = reg.check()
        self.assertEqual(len(lock["bundle_sha256"]), 64)
        self.assertEqual(lock["protocol_sha256"], reg.digest(HERE / "protocol.md"))
        self.assertNotEqual(lock["bundle_sha256"], reg.fingerprint("1"*40)["bundle_sha256"])

    def test_fixed_priority_quotas_and_no_substitution(self):
        ids = [r["id"] for r in reg.sources()]
        rows = [(s, f"T{i}") for s in ids for i in range(12)]
        selected = d.select(rows, ids)
        self.assertEqual(selected, d.select(reversed(rows), ids))
        self.assertEqual(len(selected), 40)
        for s in ids:
            self.assertEqual(sum(x == s for x, _ in selected), 8 if s in ids[:5] else 0)
        self.assertEqual(len(d.select(rows[:36], ids)), 30)
        self.assertEqual(d.select([("S06", "A")], ids), [("S06", "A")])
        with self.assertRaises(ValueError):
            d.select(rows + rows, ids)
        self.assertIsNone(d.mutation("S01", "A", ()))
        self.assertEqual(d.mutation("S01", "A", d.MUTATIONS),
                         d.mutation("S01", "A", list(reversed(d.MUTATIONS))))

    def test_paired_anchors_opt_out_and_active_laws(self):
        for control, grouped in d.matrix(self.spec, self.base):
            self.assertEqual(control["tables"], grouped["tables"])
            self.assertEqual(control["left"], d.shape_cases.validate(
                self.spec, probe_schema.contract(self.spec), grouped))
            self.assertEqual(probe_schema.visible(self.spec, control["tables"], control["left"]),
                             probe_schema.visible(self.spec, control["tables"], control["right"]))
        self.assertEqual(d.matrix(dict(self.spec, query_axioms=[]), self.base), [])
        self.assertEqual(d.matrix(dict(self.spec, axioms=[d.laws.ADD]), self.base), [])

    def test_blank_and_negative_count_do_not_earn_extra_credit(self):
        spec = dict(self.spec, axioms=[d.laws.COUNT])
        triad = probe_schema.pool(spec, 2)[0][1]
        business = pointwise.Contract(required_numeric=True, non_negative_integer=True)
        for bad in (None, -1, 0.5):
            alarm = d.score(spec, triad, cells(1, 1, bad), business)
            self.assertTrue(alarm.scalar and alarm.raw_relation)
            self.assertFalse(alarm.ordinary)
        unique = d.score(spec, triad, cells(1, 1, 3), business)
        self.assertTrue(d.panel([unique] * 12)["unique"])
        for issue in (dict(scalar=True), dict(scalar_checks=0), dict(error=True), dict(abstain=True)):
            self.assertFalse(d.panel([unique] * 11 + [replace(unique, **issue)])["residual"])
        with self.assertRaises(ValueError):
            d.panel([unique] * 11)

    def test_current_support_translates_date_keys_and_rejects_secondary_roles(self):
        spec = self.spec
        spec["schema"]["D"]["Key"] = spec["schema"]["F"]["Day"] = "int64"
        spec["relationships"][1]["toColumn"] = "Key"
        case = probe_schema.pool(spec, 42)[0][1]
        rule = pointwise.Contract(blank_on_empty=pointwise.SelectedRows("F", "Site", "Day"))
        self.assertFalse(d.score(spec, case, cells(10, 10), rule).scalar)
        self.assertTrue(d.score(spec, case, cells(None, None), rule, numeric_on_support=True).scalar)
        spec["schema"]["F"]["Other"] = "int64"
        spec["relationships"].append(dict(spec["relationships"][1], fromColumn="Other", active=False))
        case = probe_schema.pool(spec, 42)[0][1]
        with self.assertRaisesRegex(ValueError, "plain active"):
            d.score(spec, case, cells(0, 1), rule)

    def test_same_scalars_new_group_witness_and_runtime_separation(self):
        a, g = d.matrix(self.spec, self.base)[0]
        equal = d.score(self.spec, a, cells(1, 1), self.numeric)
        changed = cells(1, 2)
        for i, item in enumerate(changed):
            item.update(scope=[bool(i)], rolled=[False], visible_by_table={"F": [3]},
                        members=a["left"])
        hit = d.score(self.spec, g, changed, self.numeric)
        panels = d.panels([equal] * 72, None, [equal] * 6, [hit] * 6, planned_matrix=True)
        with self.assertRaises(ValueError):
            d.panels([equal] * 72, None, planned_matrix=True)
        incomplete = d.panels([equal] * 72, None, [equal] * 6, [hit] * 5, planned_matrix=True)
        self.assertIsNone(incomplete["primary"])
        self.assertIsNotNone(incomplete["filters"])
        self.assertIsNotNone(incomplete["baseline"])
        partial = {i: equal for i in d.FIXED[:6]}
        isolated = d.panels(partial, None, [equal] * 6, [hit] * 6, planned_matrix=True)
        self.assertIsNone(isolated["baseline"])
        self.assertTrue(isolated["primary"]["unique"])
        self.assertTrue(panels["primary"]["unique"] and panels["matrix"]["G"])
        self.assertFalse(panels["filters"]["union"])
        self.assertIsNone(panels["conditioned"])
        changed[1]["visible_by_table"] = {"F": [4]}
        self.assertTrue(d.score(self.spec, g, changed, self.numeric).abstain)
        changed[1].update(actual=None, error=True)
        broken = d.score(self.spec, g, changed, self.numeric)
        self.assertTrue(broken.error)
        self.assertFalse(broken.raw_relation or broken.scalar)

    def test_non_hits_and_seed_repeats(self):
        miss = d.score(self.spec, self.base[0][1], cells(1, 1), self.numeric)
        values = [miss] * 72
        self.assertEqual(d.curve(values, range(72), "PF")["cost12"], 13)
        values[1] = replace(miss, ordinary=True)
        result = d.curve(values, range(72), "PF")
        self.assertEqual(result["hit"], [0, 1, 1, 1, 1, 1, 1, 1])
        self.assertEqual(result["area"], 71 / 72)
        self.assertIsNone(d.curve(values, range(72), "P")["first"])
        with self.assertRaises(ValueError):
            d.paired([("A", "t", 1, 0)] * 20)

    def test_macro_weights_and_empty_primary(self):
        found = dict(residual=True, unique=True)
        missed = dict(residual=True, unique=False)
        rows = [("s", "m", "D", "semantic_fault", found, "confirmed")]
        self.assertIsNone(d.primary(rows)["macro"])
        rows += [("s", "m", "C", "semantic_fault", missed, "no_witness"),
                 ("s", "n", "C", "unknown", found, "confirmed")]
        rows += [("b", str(i), "C", "semantic_fault", found, "confirmed") for i in range(5)]
        self.assertEqual(d.primary(rows)["macro"], 0.5)
        self.assertEqual(d.primary(rows)["omit"], {"b": 0, "s": 1})
        rows += [("b", "extra", "C", "semantic_fault", found, "unresolved")]
        self.assertEqual(d.primary(rows)["confirmed"], 5)
        self.assertEqual(d.primary(rows)["provisional"], 6)
        pairs = d.paired([("x", 1, 0, 1), ("x", 2, 1, 0), ("y", 3, 1, 0), ("y", 4, None, 0)])
        self.assertEqual((pairs["macro"], pairs["higher"], pairs["lower"], pairs["incomplete"]),
                         (-0.5, 1, 2, 1))

    def test_input_contrast_and_caps(self):
        with patch("context_external.inputs", side_effect=ValueError("conditioned failed")):
            base = d.baseline(self.spec)
            with self.assertRaises(ValueError):
                d.conditioned(self.spec, "0", base)
            self.assertEqual(base, self.base)
        aware, analysis = d.conditioned(self.spec, 'CALCULATE(SUM(F[X]), F[X] > 17)', base)
        def rate(pool):
            observed = {}
            for i in d.FIXED:
                _, case = pool[i]
                sides = ("a", "b", "union") if "union" in case else ("left", "right")
                observed[i] = dict(cells=[dict(actual=0, error=False, visible_by_table=
                                                probe_schema.visible(self.spec, case["tables"], case[k]))
                                          for k in sides])
            return d.coverage(self.spec, pool, analysis, observed, "toy")["eligible"]
        self.assertEqual(rate(base), 0)
        self.assertGreater(rate(aware), 0)
        self.assertEqual(reg.budget(40, 0, 40, 0)["requests"], 13680)
        self.assertEqual(reg.budget(40, 40, 40, 20)["max_attempts"], 28056)
        with self.assertRaises(ValueError):
            reg.budget(41, 0, 0, 0)
