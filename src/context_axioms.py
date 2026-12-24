"""Business conditions for comparing a measure across filter contexts.

Moving a window forward can turn a first purchase into prior history.
prepare() checks for such changes in the population before check() compares
the measure's outputs."""
from dataclasses import dataclass
import math


IDLE = "idle_member_invariance"
IRRELEVANT = "irrelevant_row_invariance"
COUNT = "non_negative_subadditivity"
ADD = "additive_partition"
BOUNDS = "convex_combination_bounds"
WEIGHTED = "weighted_partition_identity"
PEAK = "peak_partition"
UPPER = "peak_upper_bound"
DUPLICATE = "duplicate_buyer_invariance"
SPLIT = "line_split_invariance"
CUTOFF = "cutoff_invariance"
CONTRACTS = {
    "01": (IDLE, ADD),
    "02": (IDLE, ADD, IRRELEVANT),
    "03": (IDLE, COUNT, DUPLICATE, IRRELEVANT),
    "04": (IDLE, BOUNDS, SPLIT),
    "05": (IDLE, PEAK, UPPER),
    "06": (IDLE, BOUNDS, WEIGHTED),
    "07": (IDLE, COUNT, DUPLICATE, IRRELEVANT),
    "08": (IDLE, BOUNDS, WEIGHTED),
    "09": (IDLE, COUNT, CUTOFF),
    "10": (ADD, IRRELEVANT),
}
# The calibration fixtures predate the extra transformations in the search pool.
POOL_CONTRACTS = {
    **CONTRACTS,
    **{tid: CONTRACTS[tid] + (IRRELEVANT,) for tid in ("01", "05", "06", "08", "09")},
    "04": CONTRACTS["04"] + (IRRELEVANT, WEIGHTED),
    "10": CONTRACTS["10"] + (IDLE,),
}
PAIRS = {IDLE, IRRELEVANT, DUPLICATE, SPLIT, CUTOFF}
TOLERANCE = 1e-8


@dataclass(frozen=True)
class Law:
    name: str
    weights: tuple = ()
    tolerance: float = 0


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def partition_axis(a, b, union):
    axes = []
    for axis in ("entities", "dates"):
        x, y, merged = set(a[axis]), set(b[axis]), set(union[axis])
        _require(x and y and merged == x | y, "Each union must cover exactly both nonempty parts.")
        if x != y:
            _require(x.isdisjoint(y), "A partition cannot overlap.")
            axes.append(axis)
    _require(len(axes) == 1, "Split exactly one axis and keep the other fixed.")
    return axes[0]


def _selected(rows, choice, entity="Store", day="SaleDate"):
    return [r for r in rows if r[entity] in choice["entities"] and r[day] in choice["dates"]]


def _eligible(tables, choice):
    open_days = {(r["Store"], r["WindowName"]) for r in tables["TradingStatus"] if r["OpenFull"]}
    return {s for s in choice["entities"] if (s, "Prior") in open_days and (s, "Current") in open_days}


def _weight(tid, tables, choice):
    """The denominator determines each part's contribution to the combined rate."""
    if tid == "04":
        return len({r["SaleDate"] for r in _selected(tables["Sales"], choice, "Entity")})
    if tid == "06":
        return sum(r["Revenue"] for r in _selected(tables["Sales"], choice))
    # Growth uses prior sales as the weight. A day qualifies only when the
    # store closed both reports, even if the prior day had no sales.
    previous = {r["Date"]: r["PriorDate"] for r in tables["D"]}
    complete = {(r["Store"], r["ReportDate"]) for r in tables["Reports"] if r["Complete"] == 1}
    return sum(r["Revenue"] for store in choice["entities"] for d in choice["dates"]
               if (store, d) in complete and (store, previous[d]) in complete
               for r in tables["Sales"] if r["Store"] == store and r["SaleDate"] == previous[d])


def _cohort_partition(rows, a, b):
    """Exclude splits that make a new buyer count as returning in part B."""
    first, split = min(a["dates"]), min(b["dates"])
    _require(max(a["dates"]) < split, "The first date window must precede the second.")
    # History is company-wide, including other stores and unselected gap days.
    before = {r["Buyer"] for r in rows if r["SaleDate"] < first}
    between = {r["Buyer"] for r in rows if first <= r["SaleDate"] < split}
    _require(all(r["Buyer"] not in between or r["Buyer"] in before for r in _selected(rows, b)),
             "The date split changes a buyer's cohort.")


def _triad(tid, name, case):
    a, b, union = case["a"], case["b"], case["union"]
    tables = case["tables"]
    axis = partition_axis(a, b, union)
    if name == COUNT and axis == "dates":
        if tid == "07":
            _cohort_partition(tables["Sales"], a, b)
        else:
            _require(tid == "03", "Open-order counts require a common cutoff.")
    elif name == ADD:
        if tid == "01":
            _require(axis == "entities" and all(_selected(tables["Snapshots"], p, "Entity", "SnapshotDate")
                                                for p in (a, b)), "Each account part needs an observation.")
        if tid == "10":
            _require(all(_eligible(tables, p) for p in (a, b)), "Each part needs an eligible store.")
    elif name in (BOUNDS, WEIGHTED):
        if tid == "04" and axis == "entities":
            # A trading day shared by both partitions counts once in the union.
            support = [{r["SaleDate"] for r in _selected(tables["Sales"], p, "Entity")}
                       for p in (a, b)]
            _require(support[0].isdisjoint(support[1]), "Daily means require disjoint trading days.")
        weights = tuple(_weight(tid, tables, p) for p in (a, b))
        _require(min(weights) > 0, "Both partition weights must be positive.")
        return weights
    elif name in (PEAK, UPPER):
        _require(axis == ("dates" if name == PEAK else "entities"), "Wrong peak partition axis.")
        parts = [_selected(tables["Sales"], p, "Entity") for p in (a, b)]
        _require(all(parts), "Both parts need observed trading days.")
        if name == UPPER:
            # A missing store-day contributes zero to a daily sum, which can
            # exceed a negative store peak. Signed disjoint support is unsafe.
            support = [{r["SaleDate"] for r in rows} for rows in parts]
            _require(support[0] == support[1] or all(r["Revenue"] >= 0 for rows in parts for r in rows),
                     "Signed peak bounds need identical trading-day support.")
    return ()


def _idle(tid, tables, left, right):
    changes = []
    for axis in ("entities", "dates"):
        a, b = set(left[axis]), set(right[axis])
        _require(a <= b, "An extension cannot remove a member.")
        changes.extend((axis, m) for m in b - a)
    _require(len(changes) == 1, "Add exactly one idle member.")
    axis, member = changes[0]
    keys = ({"Entity", "Store"} if axis == "entities" else
            {"SnapshotDate", "OrderDate", "ReceiptDate", "SaleDate", "ReportDate", "Opened", "Delivered"})
    for table, rows in tables.items():
        if table not in ("E", "D"):
            _require(not any(row[k] == member for row in rows for k in keys & row.keys()),
                     "The added member has a fact or report.")
    if tid == "07":
        _require(min(left["dates"]) == min(right["dates"]), "Keep the history boundary fixed.")
    if tid == "09":
        _require(max(left["dates"]) == max(right["dates"]), "Keep the closing day fixed.")


def _irrelevant(tid, tables, choice, extra):
    days = choice["dates"]
    if tid == "01":
        # Only a later observation for the same selected account supersedes this one.
        return (extra["Entity"] in choice["entities"] and extra["SnapshotDate"] in days
                and any(r["Entity"] == extra["Entity"] and r["SnapshotDate"] in days
                        and r["SnapshotDate"] > extra["SnapshotDate"] for r in tables["Snapshots"]))
    if tid == "02":
        return extra["ReceiptDate"] not in days and extra["OrderDate"] in days
    if tid == "03":
        return extra["Status"].casefold() != "paid" or extra["CustomerID"] is None
    if tid in ("04", "05", "06"):
        return extra["SaleDate"] not in days
    if tid == "07":
        return extra["SaleDate"] > max(days)
    if tid == "08":
        prior = {r["PriorDate"] for r in tables["D"] if r["Date"] in days}
        return extra["SaleDate"] not in days and extra["SaleDate"] not in prior
    if tid == "09":
        end = max(days)
        return extra["Opened"] > end or (extra["Delivered"] is not None and extra["Delivered"] <= end)
    if tid == "10":
        return extra["SaleDate"] not in days or extra["Store"] not in _eligible(tables, choice)
    return False


def _mutation(tid, name, case):
    before, after, choice = case["tables"], case["right_tables"], case["left"]
    _require(choice == case["right"], "A physical mutation requires identical selections.")
    table = {"01": "Snapshots", "02": "Payments", "09": "Orders"}.get(tid, "Sales")
    _require(before.keys() == after.keys() and all(before[k] == after[k] for k in before if k != table),
             "A mutation may only edit the designated fact table.")
    rows, new = before[table], after[table]
    _require(len(new) == len(rows) + 1, "Append one fact.")
    extra = new[-1]
    if name == SPLIT:
        edits = [(x, y) for x, y in zip(rows, new) if x != y]
        _require(len(edits) == 1, "A split must change exactly one source line.")
        old, part = edits[0]
        _require(_selected([old], choice, "Entity") and part == dict(old, Revenue=part["Revenue"])
                 and extra == dict(old, LineID=extra["LineID"], Revenue=extra["Revenue"])
                 and part["Revenue"] and extra["Revenue"]
                 and part["Revenue"] + extra["Revenue"] == old["Revenue"],
                 "A line split must conserve store, date and amount.")
        return
    _require(new[:-1] == rows, "Existing facts must remain unchanged.")
    if name == DUPLICATE:
        if tid == "03":
            existing = _selected(rows, choice, "Entity")
            _require(_selected([extra], choice, "Entity") and extra["Status"] == "Paid"
                     and extra["CustomerID"] is not None
                     and any(r["Status"] == "Paid" and r["CustomerID"] == extra["CustomerID"]
                             for r in existing), "Add a paid purchase by an already counted buyer.")
        else:
            _require(_selected([extra], choice)
                     and any(r["Buyer"] == extra["Buyer"] for r in _selected(rows, choice))
                     and any(r["Buyer"] == extra["Buyer"] and r["SaleDate"] < min(choice["dates"])
                             for r in rows), "A returning buyer needs current and company-wide earlier sales.")
        return
    _require(_irrelevant(tid, before, choice, extra), "The injected fact can affect this measure.")


def prepare(tid, case):
    """Derive the comparison and any partition weights from a validated ledger."""
    name = case["axiom"]
    _require(name in POOL_CONTRACTS.get(tid, ()), "Unsupported measure and axiom combination.")
    weights = ()
    if name == IDLE:
        _idle(tid, case["tables"], case["left"], case["right"])
    elif name == CUTOFF:
        left, right = case["left"], case["right"]
        _require(set(left["entities"]) == set(right["entities"]) and set(left["dates"]) != set(right["dates"])
                 and max(left["dates"]) == max(right["dates"]), "Change dates but preserve the closing day.")
    elif name in PAIRS:
        _mutation(tid, name, case)
    else:
        weights = _triad(tid, name, case)
    return Law(name, weights, TOLERANCE if tid in ("04", "06", "08") else 0)


def equal(x, y, tolerance):
    if x is None or y is None:
        return x is y
    return x == y if not tolerance else abs(x - y) <= tolerance


def check(law, values, errors):
    """Distinguish a failed evaluation from a valid BLANK before comparing cells."""
    name, eps = law.name, law.tolerance
    pair = name in PAIRS or name == "pair_invariance"
    _require(name in PAIRS | {"pair_invariance", COUNT, ADD, BOUNDS, WEIGHTED, PEAK, UPPER}, "Unknown axiom.")
    _require(len(values) == len(errors) == (2 if pair else 3), "Incorrect number of observations.")
    for value, error in zip(values, errors):
        _require(type(error) is bool and (not error or value is None)
                 and (value is None or (type(value) in (int, float) and math.isfinite(value))),
                 "Expected finite numeric observations, BLANK, or an explicit cell error.")
    if any(errors):
        return "runtime_error"
    if pair:
        ok = equal(*values, eps)
    elif None in values:
        # Every partition law requires numeric parts and a numeric union.
        # An empty count must be zero even if both parts are empty.
        ok = False
    else:
        a, b, union = values
        if name == COUNT:
            ok = min(a, b) >= 0 and max(a, b) <= union <= a + b and all(int(x) == x for x in values)
        elif name == ADD:
            ok = equal(union, a + b, eps)
        elif name == BOUNDS:
            ok = min(a, b) - eps <= union <= max(a, b) + eps
        elif name == WEIGHTED:
            x, y = law.weights
            _require(min(x, y) > 0, "Positive weights are required.")
            ok = equal(union, (a * x + b * y) / (x + y), eps)
        elif name == PEAK:
            ok = union == max(a, b)
        else:
            ok = union <= a + b
    return "self_consistent" if ok else "metamorphic_violation"
