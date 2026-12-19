"""Check bounded coverage independently of the canonical generation loop."""
from collections import Counter
from copy import deepcopy
from itertools import combinations_with_replacement, product
import unittest

if not __package__:
    import _checkout

import context_bounded as bounded
from context_axioms import COUNT, DUPLICATE, IDLE, IRRELEVANT, check, prepare
from context_native import axiom_views, expected_value, validate_case
from daxlab import input_hash
from scenario_common import facts, mutate


def atoms(tid):
    stores, days, buyers = ("A", "B"), bounded.DATES[tid], ("X", "Y")
    if tid == "03":
        return tuple(product(stores, days, buyers, ("Paid", "Void")))
    return tuple(product(stores, days, buyers))


def build(tid, records):
    return {"E": [{"Entity": s} for s in ("A", "B")],
            "D": [{"Date": d} for d in bounded.DATES[tid]],
            "Sales": facts(bounded.FIELDS[tid], records)}


def edge_key(tid, case):
    """Act on the edge as a whole, including which side of the filter was chosen."""
    def transform(swap_store, swap_buyer):
        def entity(x):
            return {"A": "B", "B": "A"}[x] if swap_store else x

        def row(r):
            buyer = r.get("CustomerID", r.get("Buyer"))
            if swap_buyer:
                buyer = {"X": "Y", "Y": "X"}[buyer]
            return (entity(r.get("Entity", r.get("Store"))), buyer, r["SaleDate"], r.get("Status"))

        return (tuple(sorted(map(row, case["tables"]["Sales"]))),
                row(case["right_tables"]["Sales"][-1]),
                tuple(sorted(map(entity, case["left"]["entities"]))),
                tuple(case["left"]["dates"]), case["axiom"])

    return min(transform(*p) for p in product((False, True), repeat=2))


class BoundedTests(unittest.TestCase):
    def test_raw_multiset_orbits_have_one_representative_each(self):
        # Identity fixes 1, 8, 36, 120 multisets. Each other group element
        # pairs the eight possible atoms and fixes 1, 0, 4, 0 multisets.
        for tid in ("03", "07"):
            for m, raw, unique in [(1, 9, 3), (2, 45, 15), (3, 165, 45)]:
                self.assertEqual(bounded.scope(tid, m)["raw_ledgers"], raw)
                self.assertEqual(bounded.scope(tid, m)["canonical_ledgers"], unique)
                states = bounded.ledgers(tid, m)
                self.assertEqual(len(states), unique)
                images = {input_hash(bounded.canonical(tid, build(tid, records)))
                          for n in range(m + 1)
                          for records in combinations_with_replacement(atoms(tid), n)}
                self.assertEqual({input_hash(t) for t in states}, images)
                self.assertEqual(len(images), unique)
                self.assertEqual(states[0]["Sales"], [])

    def test_renaming_unordered_rows_and_opaque_ids(self):
        for tid in ("03", "07"):
            ledger = build(tid, [atoms(tid)[0], atoms(tid)[2], atoms(tid)[-1]])
            renamed = deepcopy(ledger)
            renamed["E"] = [{"Entity": "East"}, {"Entity": "West"}]
            renamed["Sales"].reverse()
            for i, r in enumerate(renamed["Sales"]):
                k, h = ("Entity", "CustomerID") if tid == "03" else ("Store", "Buyer")
                r[k] = {"A": "West", "B": "East"}[r[k]]
                r[h] = {"X": "Zed", "Y": "New"}[r[h]]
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

    def test_full_selection_grid_legal_laws_and_reference_consistency(self):
        for tid, grid, counts in (("03", 3, (20, 45, 135, 26)), ("07", 9, (93, 237, 135, 6))):
            choices = bounded.selections(tid)
            self.assertEqual(len(set(map(input_hash, choices))), grid)
            self.assertEqual(len(choices), grid)
            cases = list(bounded.cases(tid, 3))
            self.assertEqual(Counter(c["axiom"] for c in cases),
                             dict(zip((IDLE, COUNT, IRRELEVANT, DUPLICATE), counts)))
            covered = set()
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
            self.assertEqual(covered, {input_hash((t, c)) for t in bounded.ledgers(tid, 3) for c in choices})

    def test_all_labeled_injections_project_to_valid_edges(self):
        for tid in ("03", "07"):
            edges = [case for case in bounded.cases(tid, 3) if "right_tables" in case]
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
        for tid, m in (("01", 2), ("03", 0), ("07", True), ("03", 4)):
            with self.assertRaises(ValueError):
                bounded.scope(tid, m)
        for status, buyer in (("Pending", "X"), ("Paid", None)):
            with self.assertRaises(ValueError):
                bounded.canonical("03", build("03", [("A", bounded.DATES["03"][0], buyer, status)]))
