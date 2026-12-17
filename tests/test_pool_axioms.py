"""Boundary proofs for transformations added to the parameterized pool."""
import unittest

if not __package__:
    import _checkout

from axiom_cases import cases
import context_axioms as laws
from context_native import validate_case


def fixture(tid):
    case = cases(tid, "synthetic")[0]
    return case["tables"], case["union"]


def partition(tid, name, tables, full, axis="dates"):
    a = {**full, axis: full[axis][:1]}
    b = {**full, axis: full[axis][1:]}
    view = dict(tables=tables, a=a, b=b, union=full)
    validate_case(tid, view)
    return laws.prepare(tid, dict(view, axiom=name))


def inject(tid, tables, choice, table, row):
    after = {**tables, table: [*tables[table], row]}
    validate_case(tid, dict(tables=tables, left=choice))
    validate_case(tid, dict(tables=after, right=choice))
    return laws.prepare(tid, dict(axiom=laws.IRRELEVANT, tables=tables, right_tables=after,
                                  left=choice, right=choice))


class PoolContractTests(unittest.TestCase):
    def test_superseded_snapshot_needs_a_later_selected_day_for_the_same_account(self):
        tables, full = fixture("01")
        first, second = full["entities"]
        x, y, z = full["dates"]
        row = dict(SnapshotID=88, Entity=second, SnapshotDate=y, Balance=90)
        # The second account reported a zero on z. This still supersedes y.
        inject("01", tables, full, "Snapshots", row)
        with self.assertRaisesRegex(ValueError, "injected fact"):
            inject("01", tables, dict(full, dates=[x, y]), "Snapshots", row)
        with self.assertRaisesRegex(ValueError, "injected fact"):
            inject("01", tables, full, "Snapshots", dict(row, Entity=first, SnapshotDate=z))

    def test_mean_partitions_count_trading_days_and_reject_shared_days(self):
        tables, full = fixture("04")
        self.assertEqual(partition("04", laws.WEIGHTED, tables, full).weights, (1, 2))
        self.assertEqual(partition("04", laws.WEIGHTED, tables, full, "entities").weights, (2, 1))
        # Even a zero line makes its day active in the second store.
        tables["Sales"][2]["SaleDate"] = full["dates"][0]
        for tag in (laws.BOUNDS, laws.WEIGHTED):
            with self.assertRaisesRegex(ValueError, "disjoint trading days"):
                partition("04", tag, tables, full, "entities")

    def test_counting_by_dates_requires_a_stable_population(self):
        partition("03", laws.COUNT, *fixture("03"))
        with self.assertRaisesRegex(ValueError, "cutoff"):
            partition("09", laws.COUNT, *fixture("09"))
        tables, full = fixture("07")
        other, store = full["entities"]
        x, gap, z = full["dates"]
        full = dict(entities=[store], dates=[x, z])
        partition("07", laws.COUNT, tables, full)
        with self.assertRaisesRegex(ValueError, "precede"):
            partition("07", laws.COUNT, tables, dict(full, dates=[z, x]))
        # A first purchase outside the selected store AND outside both windows
        # makes N returning in B, but new relative to the union's earlier start.
        sales = tables["Sales"]
        sales.append(dict(LineID=5, Store=other, SaleDate=gap, Buyer="N"))
        with self.assertRaisesRegex(ValueError, "cohort"):
            partition("07", laws.COUNT, tables, full)
        sales.append(dict(LineID=6, Store=other, SaleDate=sales[0]["SaleDate"], Buyer="N"))
        partition("07", laws.COUNT, tables, full)

    def test_decoy_sales_must_miss_every_dependent_date(self):
        for tid in ("04", "05", "06", "08"):
            tables, full = fixture(tid)
            later = "2032-01-01"
            tables["D"].append(dict(tables["D"][-1], Date=later))
            row = dict(tables["Sales"][0], LineID=99, SaleDate=later)
            inject(tid, tables, full, "Sales", row)
            rejected = [full["dates"][0]]
            if tid == "08":
                rejected.extend(r["PriorDate"] for r in tables["D"] if r["Date"] in full["dates"])
            for day in rejected:
                with self.subTest(task=tid, day=day), self.assertRaisesRegex(ValueError, "injected fact"):
                    inject(tid, tables, full, "Sales", dict(row, SaleDate=day))

    def test_order_decoys_observe_inclusive_opening_and_exclusive_delivery(self):
        tables, full = fixture("09")
        end, later = max(full["dates"]), "2032-01-01"
        tables["D"].append(dict(Date=later))
        row = dict(LineID=99, OrderID=99, Store=full["entities"][0], Opened=end, Delivered=end)
        inject("09", tables, full, "Orders", row)
        inject("09", tables, full, "Orders", dict(row, Opened=later, Delivered=None))
        for delivered in (None, later):
            with self.assertRaisesRegex(ValueError, "injected fact"):
                inject("09", tables, full, "Orders", dict(row, Delivered=delivered))

    def test_comparable_stores_accept_an_idle_current_day_but_no_idle_store(self):
        tables, full = fixture("10")
        day = "2032-01-01"
        tables["D"].append(dict(Date=day, WindowName="Current"))
        view = dict(tables=tables, left=full, right=dict(full, dates=[*full["dates"], day]))
        validate_case("10", view)
        laws.prepare("10", dict(view, axiom=laws.IDLE))
        # The store has no sales in this test, yet its status rows are mandatory.
        tables["Sales"] = []
        view.update(left=dict(full, entities=full["entities"][:1]), right=full)
        validate_case("10", view)
        with self.assertRaisesRegex(ValueError, "fact or report"):
            laws.prepare("10", dict(view, axiom=laws.IDLE))
