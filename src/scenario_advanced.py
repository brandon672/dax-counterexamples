"""Parameterized histories, prior-day reports, order lifetimes and trading windows.

Each ledger has four anchor days. A and B anchor positive-weight partitions,
C supplies boundary conditions and H has history only. I is entirely idle
except in the fixed-window model, which requires two status rows per store.
"""
from context_axioms import ADD, BOUNDS, COUNT, CUTOFF, DUPLICATE, IRRELEVANT, WEIGHTED
from scenario_common import calendar, facts, idle, mutate, pick, rng_for, triad


def _ledger(tid, rng, variant, prior, days, early, late):
    p, q, r, s = prior
    x, y, z, w = days
    tables = {"E": [{"Entity": key} for key in "ABCHI"],
              "D": [{"Date": d} for d in sorted([*prior, early, *days, late])]}
    amount = rng.randint(20, 65)
    # Additional lines change occupancy and multiplicity independently of dates
    # and magnitudes. Keep the boundary store out of these draws.
    extras = [(rng.choice("AB"), rng.choice(days)) for _ in range(variant)]
    if tid == "10":
        # Keep B's zero line and exact cancellation intact.
        extras = [("A", day) for _, day in extras]
    columns = "LineID Store SaleDate Revenue"
    if tid == "06":
        columns += " Cost"
        rows = [("H", p, 10, 8), ("A", x, amount, 4), ("A", y, 5, 7),
                ("B", x, 7, 1), ("B", z, 80, 70), ("B", w, 3, 6),
                ("C", x, 0, 2), ("C", y, amount, 5), ("C", y, -amount, 0),
                ("C", w, 12, 12)]
        rows.extend((store, day, rng.randint(2, 17), 9) for store, day in extras)
    elif tid == "07":
        columns = "LineID Store SaleDate Buyer"
        # Visitor first buys at A *during* the window, then at C. A measure
        # anchored to C's first visible sale would invent an earlier customer.
        rows = [("H", p, "R1"), ("B", q, "R2"), ("A", x, "R1"), ("A", y, "R1"),
                ("A", x, "Visitor"), ("C", y, "Visitor"), ("C", w, "New"),
                ("B", x, "R2"), ("B", z, "R1"), ("B", w, "R2")]
        for store, day in extras:
            # The first day has disjoint buyer sets. Later days can overlap.
            buyer = {"A": "R1", "B": "R2"}[store] if day == x else rng.choice(("R1", "R2"))
            rows.append((store, day, buyer))
    elif tid == "08":
        mapped = dict(zip(days, prior))
        for d in tables["D"]:
            d["PriorDate"] = mapped.get(d["Date"])
        rows = [("H", p, 11), ("A", p, 9), ("A", x, amount),
                ("A", q, 60), ("A", y, 4), ("B", p, 7), ("B", x, 3),
                ("B", r, amount), ("B", z, 5), ("B", s, 13), ("B", w, -4),
                ("C", p, 0), ("C", x, 10), ("C", y, 22), ("C", r, 31),
                ("C", s, 15), ("C", w, 6)]
        rows.extend((store, day, rng.randint(2, 17)) for store, day in extras)
        # Zero prior, missing prior report, reported without sales, incomplete.
        tables["Reports"] = [
            {"Store": store, "ReportDate": day, "Complete": int((store, day) != ("C", w))}
            for store in "ABC" for day in [*prior, *days] if (store, day) != ("C", q)]
    elif tid == "09":
        orders = [(1, "A", p, None), (1, "A", p, None), (2, "B", y, z),
                  (3, "B", x, None), (4, "C", x, x), (5, "C", z, w), (6, "H", p, q)]
        orders.extend((i, store, day, rng.choice((day, w, None)))
                      for i, (store, day) in enumerate(extras, 7))
        tables["Orders"] = facts("LineID OrderID Store Opened Delivered", orders)
        return tables
    else:
        for d in tables["D"]:
            d["WindowName"] = "Prior" if d["Date"] in prior else "Current"
        tables["TradingStatus"] = [
            {"Store": store, "WindowName": window, "OpenFull": flag}
            for store, flags in zip("ABCHI", [(1, 1), (1, 1), (variant % 2, 1 - variant % 2), (1, 1), (0, 0)])
            for window, flag in zip(("Prior", "Current"), flags)]
        rows = [("H", p, 10), ("A", x, amount), ("A", y, -7), ("B", q, 11),
                ("B", x, 0), ("B", z, amount), ("B", z, -amount), ("B", w, 4),
                ("C", q, 9), ("C", y, 12)]
        rows.extend((store, day, rng.randint(2, 17)) for store, day in extras)
    tables["Sales"] = facts(columns, rows)
    return tables


def _partitions(tid, tables, days):
    x, y, z, w = days
    law = COUNT if tid in ("07", "09") else ADD if tid == "10" else WEIGHTED
    splits = [("A", "B", [x]), ("AC", "B", days), ("A", "BC", [x, y, z]),
              ("A", "C", [x, y]) if tid in ("07", "09") else ("AH", "B", [x, y])]
    if tid == "07":
        splits[2] = ("A", "C", [x])  # C has no buyer on this day. Counts must include zero.
    for i, (a, b, dates) in enumerate(splits):
        tag = BOUNDS if law == WEIGHTED and i % 2 == 0 else law
        yield 3, triad(tables, tag, "entities", a, b, dates)
    if tid == "09":
        return  # A closing stock does not partition over time.
    # Excluding C from the first split keeps the newly acquired buyer out of
    # part B. At subsequent cuts both visits fall on the same side.
    for i, (stores, dates, k) in enumerate([
            ("A", [x, y], 1), ("AB", days, 2), ("ABC", days, 3), ("BH", [x, y, z], 1)]):
        tag = BOUNDS if law == WEIGHTED and i == 3 else law
        yield 4, triad(tables, tag, "dates", dates[:k], dates[k:], stores)


def _decoys(tid, tables, prior, days, late):
    p, q, _, s = prior
    x, y, z, w = days
    if tid == "09":
        n = len(tables["Orders"]) + 1
        # Closed at the cutoff or before the selected window.
        for stores, dates, delivered in [("C", [x], x), ("CH", [x], x),
                                         ("H", [z], q), ("HC", [w], q)]:
            extra = dict(LineID=n, OrderID=n, Store=stores[0], Opened=p, Delivered=delivered)
            yield 5, mutate(tables, IRRELEVANT, pick(stores, dates), "Orders", extra)
        future = dict(LineID=n, OrderID=n, Store="A", Opened=late, Delivered=None)
        for stores, dates in [("A", [x, y]), ("ABC", days)]:
            yield 6, mutate(tables, IRRELEVANT, pick(stores, dates), "Orders", future)
            yield 6, {"axiom": CUTOFF, "tables": tables,
                      "left": pick(stores, dates[-1:]), "right": pick(stores, dates)}
        return

    # Each extra row is shared across two selections. Mapped prior dates are
    # dependencies of a reported comparison, so the decoy excludes day w.
    before = dict(Store="A", SaleDate=p, Revenue=21)
    after = dict(Store="B", SaleDate=late, Revenue=-5)
    first_law = IRRELEVANT
    if tid == "06":
        before.update(Cost=8)
        after.update(Cost=3)
    elif tid == "07":
        first_law = DUPLICATE
        before = dict(Store="A", SaleDate=z, Buyer="R1")
        after = dict(Store="B", SaleDate=late, Buyer="Future")
    elif tid == "08":
        before.update(SaleDate=s)
    else:
        after.update(Store="C", SaleDate=x)
    for law, row, groups in [(first_law, before, ("A", "AB")), (IRRELEVANT, after, ("BC", "ABC"))]:
        for stores, dates in zip(groups, ([x, y, z], [x, z])):
            extra = dict(row, LineID=len(tables["Sales"]) + 1)
            yield 6, mutate(tables, law, pick(stores, dates), "Sales", extra)


def proposals(tid, seed):
    if tid not in {"06", "07", "08", "09", "10"}:
        raise ValueError("Unknown advanced indicator.")
    rng = rng_for(tid, seed)
    variants = rng.sample(range(6), 3)
    # Reserve one sparse cohort ledger so an injected revisit always adds
    # a distinct purchase day, even if the other ledgers have dense histories.
    if tid == "07" and 0 not in variants:
        variants[0] = 0
    for variant in variants:
        start = calendar("2031-01-01", [rng.randrange(730)])[0]
        # Vary the spacing of observations without changing their temporal order.
        offsets = [0, *sorted(rng.sample(range(1, 8), 3))]
        days = calendar(start, offsets)
        prior = calendar(start, (d - 365 for d in offsets))
        early, late = calendar(start, [-1 if tid == "10" else -366, offsets[-1] + 1])
        x, y, z, w = days
        tables = _ledger(tid, rng, variant, prior, days, early, late)
        if tid != "10":  # Mandatory window status makes a truly idle store impossible.
            for stores, dates in [("A", [x]), ("AB", days), ("H", [y, z]), ("AC", [x, y])]:
                yield 1, idle(tables, pick(stores, dates), "entities", "I")
        for stores, dates, member in [("B", [x], early), ("AB", days, late),
                                      ("H", [z, w], early), ("C", [x, y], late)]:
            # Cohorts require the same start and open orders the same cutoff.
            extension = {"07": late, "09": early}.get(tid, member)
            yield 2, idle(tables, pick(stores, dates), "dates", extension)
        yield from _partitions(tid, tables, days)
        if tid != "09":
            boundaries = [("C", d) for d in days]
            if tid == "10":
                boundaries = [("B", x), ("B", z), ("H", y), ("C", y)]
            for store, day in boundaries:
                yield 5, idle(tables, pick(store, [day]), "dates", late)
        yield from _decoys(tid, tables, prior, days, late)
