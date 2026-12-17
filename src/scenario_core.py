"""Account and transaction probes. Vary grain, sign, overlap and window width."""

from context_axioms import ADD, BOUNDS, COUNT, DUPLICATE, IRRELEVANT, PEAK, SPLIT, UPPER, WEIGHTED
from scenario_common import calendar, facts, idle, mutate, pick, rng_for, triad


def _ledger(tid, rng, width):
    """H has history only. C and D isolate a zero line and a reversal or filtered sale."""
    start = f"{rng.randrange(2024, 2040)}-01-30"
    offset = rng.randrange(2, 6)
    days = calendar(start, range(-offset, 6 + width))
    # Reserve an idle date at each end and a post-window date for decoys.
    history, window = days[1:offset], days[offset:-2]
    x, y, z, *middle, end = window
    prior = history[-1]
    k, v = rng.randrange(12, 60), rng.randrange(70, 105)
    tables = {"E": [{"Entity": s} for s in "ABCDHI"], "D": [{"Date": d} for d in days]}
    if tid == "01":
        # The last observation for B is a real zero, later than A's closing date.
        rows = [("A", x, v), ("A", z, k), ("B", y, k), ("B", end, 0),
                ("C", x, 0), ("D", y, -k)]
        rows.extend(("H", day, v - i) for i, day in enumerate(history))
        rows.extend((rng.choice("AB"), day, rng.choice((-k, v))) for day in middle)
        tables["Snapshots"] = facts("SnapshotID Entity SnapshotDate Balance", rows)
    elif tid == "02":
        # A single out-of-window order has multiple in-window receipts.
        rows = [("A", 1, prior, x, v), ("A", 1, prior, z, k), ("B", 2, x, y, k),
                ("B", 3, y, end, -v), ("C", 4, x, x, 0), ("D", 5, prior, y, -k)]
        rows.extend(("H", 10 + i, day, day, k) for i, day in enumerate(history))
        rows.extend(("A", 1, prior, day, rng.choice((-v, k))) for day in middle)
        tables["Payments"] = facts("PaymentID Entity OrderID OrderDate ReceiptDate Amount", rows)
    elif tid == "03":
        rows = [("A", x, "P", "Paid"), ("A", z, "P", "Paid"),
                ("B", y, "P", "Paid"), ("B", end, "U", "Paid"),
                ("C", x, "Q", "Void"), ("D", y, None, "Paid")]
        rows.extend(("H", day, rng.choice(("P", "Q")), "Paid") for day in history)
        rows.extend(("B", day, "U", rng.choice(("Paid", "Pending"))) for day in middle)
        tables["Sales"] = facts("LineID Entity SaleDate CustomerID Status", rows)
    else:
        # Daily means use disjoint store supports. Signed peaks require matched supports.
        rows = [("A", x, v), ("A", z, -k), ("B", y, k), ("B", end, v),
                ("C", x, 0), ("D", y, -k)]
        if tid == "05":
            rows.extend([("A", y, -v), ("A", end, -k), ("B", x, -k), ("B", z, k)])
        rows.extend(("H", day, v - i) for i, day in enumerate(history))
        for day in middle:
            for store in ("AB" if tid == "05" else rng.choice("AB")):
                rows.append((store, day, rng.choice((k, -k, v))))
        tables["Sales"] = facts("LineID Entity SaleDate Revenue", rows)
    return tables, window


def _partitions(tid, tables, dates):
    law = {"01": ADD, "02": ADD, "03": COUNT, "04": WEIGHTED, "05": UPPER}[tid]
    # Dropping the first two days gives disjoint buyer sets for A and B.
    third = dates[2:] if tid == "03" else dates[1:]
    for a, b, window in (("A", "B", dates), ("AC", "B", dates[:3]),
                         ("A", "BD", third), ("AC", "BD", dates)):
        yield 3, triad(tables, law, "entities", a, b, window)
    # A closing balance is not additive across periods.
    if tid == "01":
        return
    for i, (stores, window) in enumerate((("AB", dates), ("ABCD", dates[1:]),
                                          ("AB", dates[:3]), ("AB", dates[2:]))):
        midpoint = len(window) // 2
        if tid == "04":
            law = WEIGHTED if i % 2 == 0 else BOUNDS
        elif tid == "05":
            law = PEAK
        yield 4, triad(tables, law, "dates", window[:midpoint], window[midpoint:], stores)


def _boundaries(tid, tables, dates):
    x, y = dates[:2]
    if tid == "03":
        # Add an unrelated voided sale to a scope with only nonqualifying rows.
        extra = dict(LineID=len(tables["Sales"]) + 1, Entity="C", SaleDate=x,
                     CustomerID="Ignored", Status="Void")
        for stores in ("C", "CD"):
            yield 5, mutate(tables, IRRELEVANT, pick(stores, [x, y]), "Sales", extra)
        choices = [("D", [y]), ("D", [x])]
    else:
        # C has a recorded zero. B and D cancel on the same day. H has no current row.
        choices = [("C", [x]), ("BD", [y]), ("D", [x]), ("H", dates[:3])]
    for stores, window in choices:
        yield 5, idle(tables, pick(stores, window), "entities", "I")


def _decoys(tid, tables, dates):
    _, y, z = dates[:3]
    future = tables["D"][-2]["Date"]
    table = {"01": "Snapshots", "02": "Payments"}.get(tid, "Sales")
    rows = tables[table]
    key = len(rows) + 1
    for i, (stores, window) in enumerate((("AC", dates[:3]), ("ABC", dates),
                                          ("ACD", dates), ("ABCD", dates[:3]))):
        choice = pick(stores, window)
        if tid == "01":
            extra = dict(SnapshotID=key, Entity="A", SnapshotDate=y, Balance=-17)
        elif tid == "02":
            extra = dict(PaymentID=key, Entity="A", OrderID=30, OrderDate=y,
                         ReceiptDate=future, Amount=17)
        elif tid == "03":
            # The same buyer revisits another store. The company-wide set stays fixed.
            extra = dict(LineID=key, Entity="C", SaleDate=z, CustomerID="P", Status="Paid")
            yield 6, mutate(tables, DUPLICATE, choice, table, extra)
            continue
        elif tid == "04" and i < 2:
            old = rows[0]
            amount = old["Revenue"] // 2
            split = mutate(tables, SPLIT, choice, table, dict(old, LineID=key, Revenue=amount))
            split["right_tables"][table][0] = dict(old, Revenue=old["Revenue"] - amount)
            yield 6, split
            continue
        else:
            extra = dict(LineID=key, Entity="A", SaleDate=future, Revenue=200)
        yield 6, mutate(tables, IRRELEVANT, choice, table, extra)


def proposals(tid, seed):
    rng = rng_for(tid, seed)
    for width in rng.sample(range(5), 3):
        tables, dates = _ledger(tid, rng, width)
        for stores, window in (("A", dates[:1]), ("AB", dates), ("BH", dates[1:3]), ("H", dates[1:2])):
            yield 1, idle(tables, pick(stores, window), "entities", "I")
        for stores, window, index in (("A", dates[2:3], 0), ("AB", dates, -1),
                                      ("CD", dates[:2], -1), ("H", dates, 0)):
            yield 2, idle(tables, pick(stores, window), "dates", tables["D"][index]["Date"])
        yield from _partitions(tid, tables, dates)
        yield from _boundaries(tid, tables, dates)
        yield from _decoys(tid, tables, dates)
