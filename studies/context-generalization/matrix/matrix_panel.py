"""Small, deliberately constructed matrix cases. No benchmark or external data."""
from context_axioms import ADD, IDLE
from shape_cases import LAWS


def model():
    return {
        "schema": {"Store": {"StoreName": "string", "Region": "string"},
                   "Calendar": {"Day": "dateTime"},
                   "Sales": {"ID": "int64", "Shop": "string", "Sold": "dateTime", "Amount": "int64"}},
        "keys": {"Sales": "ID"},
        "measure_table": "Sales",
        "axes": {"entity": ["Store", "StoreName"], "date": ["Calendar", "Day"]},
        "relationships": [
            dict(fromTable="Sales", fromColumn="Shop", toTable="Store", toColumn="StoreName"),
            dict(fromTable="Sales", fromColumn="Sold", toTable="Calendar", toColumn="Day")],
        "hierarchy": [["Store", "Region"], ["Store", "StoreName"]],
        "axioms": [IDLE, ADD],
        "query_axioms": list(LAWS),
    }


DAYS = ["2025-06-01", "2025-06-02", "2025-06-03"]
SHOPS = ["A", "B", "C", "D", "Idle"]
OUTER = dict(entities=SHOPS[:3], dates=DAYS[:2])
BASE = "SUM(Sales[Amount])"
DOUBLE = "IF(ISINSCOPE(Store[StoreName]), SUM(Sales[Amount]) * 2, SUM(Sales[Amount]))"


def ledger():
    return {
        "Store": [dict(StoreName=s, Region=r) for s, r in
                  zip(SHOPS, ("North", "North", "South", "West", "West"))],
        "Calendar": [dict(Day=d) for d in DAYS],
        "Sales": [dict(ID=i + 1, Shop=s, Sold=DAYS[d], Amount=n)
                  for i, (s, d, n) in enumerate([("A", 0, 40), ("A", 1, 60), ("B", 0, 30), ("B", 1, 70),
                                                  ("C", 0, 11), ("C", 1, 19), ("D", 0, 1000)])],
    }


STORE = "Store[StoreName]"
DAY = "'Calendar'[Day]"
SCOPE = f"ISINSCOPE({STORE})"
BY_DAY = f"ISINSCOPE({DAY})"
ITERATED = f"SUMX(VALUES({STORE}), CALCULATE({BASE}))"
SELECTED = f"CALCULATE({BASE}, ALLSELECTED({STORE}))"

# These labels define the development strata before requests are built. Only
# an explicit business contract, never the fault label, authorizes a verdict.
PANEL = {
    "revenue": ("correct", BASE),
    "transition": ("correct", ITERATED),
    "single_or_sum": ("correct", f"IF(HASONEVALUE({STORE}), {BASE}, {ITERATED})"),
    "blank": ("correct", f"IF({BASE} <= 100, BLANK(), {BASE})"),
    "scope_double": ("fault", DOUBLE),
    "day_double": ("fault", f"IF({BY_DAY}, {BASE} * 2, {BASE})"),
    "joint_blank": ("fault", f"IF({SCOPE} && {BY_DAY}, BLANK(), {BASE})"),
    "entity_subtotal": ("fault", f"IF({SCOPE} && NOT({BY_DAY}), 0, {BASE})"),
    "date_subtotal": ("fault", f"IF({BY_DAY} && NOT({SCOPE}), 0, {BASE})"),
    "region_subtotal": ("fault", f"IF(ISINSCOPE(Store[Region]) && NOT({SCOPE}), 0, {BASE})"),
    "selected_leak": ("fault", SELECTED),
    "lost_total": ("fault", f"IF(ISBLANK(SELECTEDVALUE({STORE})), 0, {BASE})"),
    "missing_transition": ("fault", f"SUMX(VALUES({STORE}), {BASE})"),
    "share": ("opt_out", f"DIVIDE({BASE}, {SELECTED})"),
    "level": ("opt_out", f"IF(ISINSCOPE(Store[Region]), 2, IF({SCOPE}, 1, 0))"),
    "throws": ("diagnostic", f'IF({SCOPE}, ERROR("group"), BLANK())'),
    "text": ("diagnostic", f'IF({SCOPE}, "check", 2)'),
}


def contract(name):
    spec = model()
    if name in {"share", "level"}:
        spec["query_axioms"] = []
    if name in {"share", "level", "blank", "throws", "text"}:
        spec["axioms"] = [IDLE]
    return spec


def _idle(selection, axis):
    extra = SHOPS[-1] if axis == "entities" else DAYS[-1]
    right = dict(selection, **{axis: selection[axis] + [extra]})
    return dict(axiom=IDLE, left=selection, right=right, tables=ledger())


def _split(axis):
    return dict(axiom=ADD, tables=ledger(), union=OUTER,
                a=dict(OUTER, **{axis: OUTER[axis][:1]}),
                b=dict(OUTER, **{axis: OUTER[axis][1:]}))


def arms(spec, model):
    """Match the scalar anchor in each replaced pair and keep the same four controls."""
    import shape_cases

    shared = [_idle(dict(entities=["B"], dates=[DAYS[1]]), "entities"),
              _idle(dict(entities=["C"], dates=DAYS[:2]), "dates")]
    if ADD in spec["axioms"]:
        shared.extend(_split(k) for k in ("entities", "dates"))
    else:
        shared += [_idle(dict(entities=["A", "C"], dates=[DAYS[1]]), k)
                   for k in ("entities", "dates")]
    # Inspection-only controls still execute exactly the same grouped queries.
    # Classification uses the unmodified declaration.
    layout = dict(spec, query_axioms=list(LAWS))
    matrix = [shape_cases.build(layout, model, ledger(), OUTER, pat)
              for pat in shape_cases.patterns(layout, model)]
    # North has two shops. Use its other leaf so each arm has twelve unique probes.
    matrix[-1]["groups"][-1]["value"] = "B"
    scalar = [_idle(shape_cases.validate(layout, model, case), axis)
              for case, axis in zip(matrix, ("entities", "dates", "entities", "dates",
                                            "entities", "dates", "entities", "dates"), strict=True)]
    return {"filters": shared + scalar, "mixed": shared + matrix}
