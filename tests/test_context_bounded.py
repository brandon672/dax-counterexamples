"""Check bounded coverage independently of the canonical generation loop."""
from collections import Counter
from copy import deepcopy
from itertools import combinations_with_replacement, permutations, product
import unittest

if not __package__:
    import _checkout

import context_bounded as bounded
from context_axioms import ADD, BOUNDS, COUNT, DUPLICATE, IDLE, IRRELEVANT, SPLIT, WEIGHTED, check, prepare
from context_native import axiom_views, expected_value, validate_case
from daxlab import input_hash
from scenario_common import facts, mutate


def atoms(tid):
    stores, days, buyers = ("A", "B"), bounded.DATES[tid], ("X", "Y")
    if tid == "01":
        return tuple(product(stores, days, (0, 1)))
    if tid == "03":
        return tuple(product(stores, days, (*buyers, None), ("Paid", "Void")))
    if tid == "04":
        return tuple(product(stores, days, (-1, 0, 1)))
    return tuple(product(stores, days, buyers))


def build(tid, records):
    return {"E": [{"Entity": s} for s in ("A", "B")],
            "D": [{"Date": d} for d in bounded.DATES[tid]],
            ("Snapshots" if tid == "01" else "Sales"): facts(bounded.FIELDS[tid], records)}


def labeled(tid, n):
    if tid == "01":
        # Each slot independently holds no snapshot, a zero or a one.
        slots = tuple(product(("A", "B"), bounded.DATES[tid]))
        for values in product((None, 0, 1), repeat=len(slots)):
            rows = tuple((*key, v) for key, v in zip(slots, values) if v is not None)
            if len(rows) == n:
                yield rows
    else:
        yield from combinations_with_replacement(atoms(tid), n)


def orbit_key(tid, rows):
    """Use the values themselves, independent of the generator's atom numbering."""
    days = bounded.DATES[tid]
    dates = permutations(days) if tid == "04" else (days,)
    buyers = ({"X": "Y", "Y": "X"}, {}) if tid in ("03", "07") else ({},)
    images = []
    for stores, labels, ids in product(({}, {"A": "B", "B": "A"}), dates, buyers):
        mapping = dict(zip(days, labels))
        images.append(tuple(sorted((stores.get(s, s), mapping[d], "" if v is None else ids.get(v, v), *rest)
                                   for s, d, v, *rest in rows)))
    return min(images)


def edge_key(tid, case):
    """Act on the edge as a whole, including which side of the filter was chosen."""
    def transform(swap_store, swap_buyer):
        def entity(x):
            return {"A": "B", "B": "A"}[x] if swap_store else x

        def row(r):
            buyer = r.get("CustomerID", r.get("Buyer"))
            if swap_buyer and buyer is not None:
                buyer = {"X": "Y", "Y": "X"}[buyer]
            return (entity(r.get("Entity", r.get("Store"))), buyer or "", r["SaleDate"], r.get("Status"))

        return (tuple(sorted(map(row, case["tables"]["Sales"]))),
                row(case["right_tables"]["Sales"][-1]),
                tuple(sorted(map(entity, case["left"]["entities"]))),
                tuple(case["left"]["dates"]), case["axiom"])

    return min(transform(*p) for p in product((False, True), repeat=2))


class BoundedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {tid: list(bounded.cases(tid, 3)) for tid in ("01", "03", "04", "07")}

    def test_raw_multiset_orbits_have_one_representative_each(self):
        # Counts by exact cardinality. Empty ledgers always form a single orbit.
        counts = {"01": ((1, 8, 24, 32), (1, 4, 14, 16)),
                  "03": ((1, 12, 78, 364), (1, 4, 26, 100)),
                  "04": ((1, 18, 171, 1140), (1, 3, 24, 119)),
                  "07": ((1, 8, 36, 120), (1, 2, 12, 30))}
        for tid, (raw, unique) in counts.items():
            table = "Snapshots" if tid == "01" else "Sales"
            images = {}
            for m in range(4):
                labeled_states = list(labeled(tid, m))
                self.assertEqual(len(labeled_states), raw[m])
                for records in labeled_states:
                    key = orbit_key(tid, records)
                    canonical = input_hash(bounded.canonical(tid, build(tid, records)))
                    self.assertEqual(images.setdefault(key, canonical), canonical)
                self.assertEqual(len(images), sum(unique[:m + 1]))
                if not m:
                    continue
                scope = bounded.scope(tid, m)
                self.assertEqual(scope["raw_ledgers"], sum(raw[:m + 1]))
                self.assertEqual(scope["canonical_ledgers"], len(images))
                states = bounded.ledgers(tid, m)
                self.assertEqual(len(states), len(images))
                self.assertEqual({input_hash(t) for t in states}, set(images.values()))
                self.assertEqual(len(set(images.values())), len(images))
                self.assertEqual(states[0][table], [])

    def test_renaming_unordered_rows_and_opaque_ids(self):
        for tid in ("03", "07"):
            ledger = build(tid, [atoms(tid)[0], atoms(tid)[2], atoms(tid)[-1]])
            renamed = deepcopy(ledger)
            renamed["E"] = [{"Entity": "East"}, {"Entity": "West"}]
            renamed["Sales"].reverse()
            for i, r in enumerate(renamed["Sales"]):
                k, h = ("Entity", "CustomerID") if tid == "03" else ("Store", "Buyer")
                r[k] = {"A": "West", "B": "East"}[r[k]]
                r[h] = {"X": "Zed", "Y": "New", None: None}[r[h]]
                r["LineID"] = 70 + i
            self.assertEqual(bounded.canonical(tid, ledger), bounded.canonical(tid, renamed))

    def test_non_isomorphic_variations_survive(self):
        for tid in ("03", "07"):
            x = atoms(tid)[0]
            other = [x, ("B", *x[1:]), (*x[:2], "Y", *x[3:]),
                     ("B", x[1], "Y", *x[3:]), atoms(tid)[1]]
            if tid == "07":
                other[-1] = ("A", bounded.DATES[tid][1], "X")
            images = [bounded.canonical(tid, build(tid, [x, y])) for y in other]
            images.append(bounded.canonical(tid, build(tid, [x])))
            self.assertEqual(len(set(map(input_hash, images))), 6)

    def test_null_is_a_fixed_color_and_paid_null_insertion_is_irrelevant(self):
        d = bounded.DATES["03"][0]
        blank = bounded.canonical("03", build("03", [("A", d, None, "Paid")]))
        self.assertNotEqual(blank, bounded.canonical("03", build("03", [("A", d, "X", "Paid")])))
        self.assertIsNone(blank["Sales"][0]["CustomerID"])
        edges = [c for c in self.cases["03"] if "right_tables" in c
                 and c["right_tables"]["Sales"][-1]["CustomerID"] is None]
        self.assertTrue(edges)
        self.assertTrue(all(c["axiom"] == IRRELEVANT for c in edges))
        self.assertTrue(any(not c["tables"]["Sales"] and c["right_tables"] == blank
                            and c["left"]["entities"] == ["A"] for c in edges))

    def test_snapshot_grain_fixed_chronology_and_staggered_balance(self):
        first, last = bounded.DATES["01"]
        def canonical(rows):
            return bounded.canonical("01", build("01", rows))
        with self.assertRaisesRegex(ValueError, "one snapshot"):
            canonical([("A", first, 0), ("A", first, 1)])
        self.assertNotEqual(canonical([("A", first, 0)]), canonical([("A", last, 0)]))
        ledger = canonical([("A", first, 1), ("B", last, 0)])
        case = next(c for c in self.cases["01"] if c["tables"] == ledger and c["axiom"] == ADD)
        self.assertEqual([expected_value("01", case, side) for side in ("a", "b", "union")], [1, 0, 1])
        self.assertEqual(check(prepare("01", case), [1, 0, 0], [False] * 3), "metamorphic_violation")
        for c in self.cases["01"]:
            if "right_tables" in c:
                rows = c["right_tables"]["Snapshots"]
                self.assertEqual(len({(r["Entity"], r["SnapshotDate"]) for r in rows}), len(rows))

    def test_mean_splits_keep_nonzero_signed_parts_on_one_trading_day(self):
        splits = [c for c in self.cases["04"] if c["axiom"] == SPLIT]
        directions = set()
        for c in splits:
            old, new = c["tables"]["Sales"], c["right_tables"]["Sales"]
            row, = [r for r, s in zip(old, new) if r != s]
            part, = [s for s in new if s["LineID"] == row["LineID"]]
            self.assertEqual(row["Revenue"], 0)
            for child in (part, new[-1]):
                self.assertEqual((child["Entity"], child["SaleDate"]), (row["Entity"], row["SaleDate"]))
            directions.add((part["Revenue"], new[-1]["Revenue"]))
        self.assertEqual(directions, {(-1, 1), (1, -1)})

    def test_mean_exchangeable_days_do_not_merge_distinct_support_patterns(self):
        d, e, f = bounded.DATES["04"]
        def canonical(rows):
            return bounded.canonical("04", build("04", rows))
        same = canonical([("A", d, 1), ("B", d, 1)])
        self.assertNotEqual(same, canonical([("A", d, 1), ("B", e, 1)]))
        self.assertNotEqual(same, canonical([("A", d, 1), ("B", d, -1)]))
        ledger = canonical([("A", d, -1), ("A", e, -1), ("B", f, 0)])
        for x, y, z in permutations((d, e, f)):
            self.assertEqual(ledger, canonical([("A", z, 0), ("B", x, -1), ("B", y, -1)]))

        # Ignoring the store filter counts a third trading day. Both means
        # still bound the union, but their weights are wrong for store A.
        matching = [c for c in self.cases["04"] if c["tables"] == ledger and "union" in c
                    and c["a"] == {"entities": ["A"], "dates": [d]} and c["b"]["dates"] == [e, f]]
        laws = {c["axiom"]: prepare("04", c) for c in matching}
        self.assertEqual(laws[WEIGHTED].weights, (1, 1))
        values = [-1, -0.5, -2 / 3]
        self.assertEqual(check(laws[BOUNDS], values, [False] * 3), "self_consistent")
        self.assertEqual(check(laws[WEIGHTED], values, [False] * 3), "metamorphic_violation")

    def test_full_selection_grid_legal_laws_and_reference_consistency(self):
        for tid, grid, counts in (
                ("01", 9, {IDLE: 66, ADD: 48, IRRELEVANT: 40}),
                ("03", 3, {IDLE: 51, COUNT: 131, IRRELEVANT: 603, DUPLICATE: 38}),
                ("04", 21, {IDLE: 1861, BOUNDS: 762, WEIGHTED: 762, IRRELEVANT: 3024, SPLIT: 272}),
                ("07", 9, {IDLE: 93, COUNT: 237, IRRELEVANT: 135, DUPLICATE: 6})):
            choices = bounded.selections(tid)
            self.assertEqual(len(set(map(input_hash, choices))), grid)
            self.assertEqual(len(choices), grid)
            cases = self.cases[tid]
            self.assertEqual(Counter(c["axiom"] for c in cases), counts)
            covered = set()
            for tables in bounded.ledgers(tid, 3):
                grid_view = {"tables": tables, **{f"v{i:03d}": c for i, c in enumerate(choices)}}
                validate_case(tid, grid_view)
            for case in cases:
                validate_case(tid, case)
                values = []
                for view in axiom_views(tid, case):
                    for side in view:
                        if side == "tables":
                            continue
                        values.append(expected_value(tid, view, side))
                        if case["axiom"] == COUNT:
                            covered.add(input_hash((view["tables"], view[side])))
                self.assertEqual(check(prepare(tid, case), values, [False] * len(values)), "self_consistent")
            if COUNT in counts:
                self.assertEqual(covered, {input_hash((t, c)) for t in bounded.ledgers(tid, 3) for c in choices})

    def test_all_labeled_injections_project_to_valid_edges(self):
        for tid in ("03", "07"):
            edges = [case for case in self.cases[tid] if "right_tables" in case]
            representatives = {edge_key(tid, case) for case in edges}
            self.assertEqual(len(representatives), len(edges))
            universe = set()
            for n in range(3):
                for rows in combinations_with_replacement(atoms(tid), n):
                    before = build(tid, rows)
                    for extra in atoms(tid):
                        row = build(tid, (*rows, extra))["Sales"][-1]
                        for choice in bounded.selections(tid):
                            for law in (DUPLICATE, IRRELEVANT):
                                case = mutate(before, law, choice, "Sales", row)
                                try:
                                    prepare(tid, case)
                                except ValueError:
                                    continue
                                universe.add(edge_key(tid, case))
            self.assertEqual(representatives, universe)

    def test_invalid_scopes_fail_closed(self):
        for tid, m in (("02", 2), ("03", 0), ("07", True), ("03", 4), ("04", 1.5)):
            with self.assertRaises(ValueError):
                bounded.scope(tid, m)
        for status, buyer in (("Pending", "X"), ("Pending", None)):
            with self.assertRaises(ValueError):
                bounded.canonical("03", build("03", [("A", bounded.DATES["03"][0], buyer, status)]))
        with self.assertRaises(ValueError):
            bounded.canonical("03", build("03", [("A", bounded.DAYS[0], buyer, "Paid") for buyer in "XYZ"]))
        for tid, amount in (("04", 2), ("01", -1)):
            with self.assertRaises(ValueError):
                bounded.canonical(tid, build(tid, [("A", bounded.DAYS[0], amount)]))
