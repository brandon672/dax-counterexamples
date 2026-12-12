"""Generate pairs of total contexts whose business value must stay the same."""

from datetime import date, timedelta
from random import Random

from context_native import validate_case, visible_rows


RULES = {
    "01": ("idle_date", "staggered_balance", "earlier_snapshot"),
    "03": ("unpaid_only", "repeat_buyer", "blank_customer"),
    "07": ("empty_entity", "repeat_buyer", "first_time_buyer"),
}


def _selection_delta(left, right):
    """Only one new member may become visible. Neither axis can lose a member."""
    added = []
    for axis in ("entities", "dates"):
        before, after = set(left[axis]), set(right[axis])
        if not before <= after:
            return None
        added.extend((axis, member) for member in after - before)
    return added[0] if len(added) == 1 else None


def _balances(rule, delta, left, before, extra):
    axis, member = delta
    if not before:
        return False
    if rule == "idle_date":
        return axis == "dates" and member > max(left["dates"]) and not extra
    if rule == "earlier_snapshot":
        return (axis == "dates" and member < min(left["dates"]) and bool(extra)
                and {r["Entity"] for r in extra} <= {r["Entity"] for r in before})
    if axis != "entities" or not extra:
        return False
    new_latest = max(extra, key=lambda r: r["SnapshotDate"])
    return (new_latest["Balance"] == 0
            and new_latest["SnapshotDate"] > max(r["SnapshotDate"] for r in before))


def _paying_customers(rule, before, extra):
    if not extra:
        return False
    if rule == "unpaid_only":
        return not before and all(r["Status"] != "Paid" and r["CustomerID"] is not None for r in extra)
    if rule == "blank_customer":
        return all(r["Status"] == "Paid" and r["CustomerID"] is None for r in extra)
    paid = {r["CustomerID"] for r in before if r["Status"] == "Paid" and r["CustomerID"] is not None}
    return all(r["Status"] == "Paid" and r["CustomerID"] in paid for r in extra)


def _returning_buyers(rule, case, delta, before, extra):
    start = min(case["left"]["dates"])
    if start != min(case["right"]["dates"]):
        return False
    # Historical purchases belong to the whole company, even if that shop is filtered out.
    prior = {r["Buyer"] for r in case["rows"] if r["SaleDate"] < start}
    current = {r["Buyer"] for r in before}
    if not prior & current:
        return False
    if rule == "empty_entity":
        return delta[0] == "entities" and not extra
    newcomers = {r["Buyer"] for r in extra}
    if rule == "first_time_buyer":
        return bool(newcomers) and newcomers.isdisjoint(prior | current)
    return bool(newcomers) and newcomers <= prior & current


def valid_pair(task_id, rule_name, case):
    """Recheck the relation after every proposed row or shared filter deletion."""
    if rule_name not in RULES.get(task_id, ()):
        return False
    try:
        validate_case(task_id, case)
    except (TypeError, ValueError):
        return False
    delta = _selection_delta(case["left"], case["right"])
    if not delta:
        return False
    before = visible_rows(task_id, case, "left")
    extra = [r for r in visible_rows(task_id, case, "right") if r not in before]
    if task_id == "01":
        legal = _balances(rule_name, delta, case["left"], before, extra)
    elif task_id == "03":
        legal = _paying_customers(rule_name, before, extra)
    else:
        legal = _returning_buyers(rule_name, case, delta, before, extra)
    if legal and rule_name == "staggered_balance":
        # The original generator selects one account before the zero-balance extension.
        return (len(case["left"]["entities"]) == 1
                and max(before, key=lambda r: r["SnapshotDate"])["Balance"] != 0)
    return legal


def _snapshots(rule, rng, variant, case):
    base, added, other = case["entities"]
    days = case["calendar"]
    start, mid, end = case["left"]["dates"]
    value = rng.randint(20, 120) * (-1 if variant == 2 else 1)
    records = [(base, start, value + 4), (base, mid, value), (other, end, -7)]
    right = case["right"]
    if rule == "staggered_balance":
        right["entities"].append(added)
        records.extend([(added, start, value + 9), (added, end, 0)])
    elif rule == "idle_date":
        right["dates"].append(days[-1])
        records.append((base, end, 0 if variant == 1 else value + 3))
    else:
        right["dates"].insert(0, days[1])
        records.append((base, days[1], value + 9))
    return [{"SnapshotID": i, "Entity": account, "SnapshotDate": day, "Balance": amount}
            for i, (account, day, amount) in enumerate(records, 1)]


def _sales(task_id, rule, rng, variant, case):
    base, added, other = case["entities"]
    days = case["calendar"]
    start, mid, end = case["left"]["dates"]
    buyer, new, outside = (f"C{n}" for n in rng.sample(range(100, 999), 3))
    right = case["right"]
    if variant == 1 and rule != "empty_entity":
        right["dates"].append(days[-1])
        target = (base, days[-1])
    else:
        right["entities"].append(added)
        target = (added, mid)

    if task_id == "03":
        records = [(other, start, outside, "Paid"), (base, days[0], new, "Paid")]
        if rule == "unpaid_only":
            records.append((*target, buyer, "Pending" if variant == 2 else "Void"))
        else:
            records.extend([(base, end, buyer, "Paid"), (base, start, new, "Void")])
            records.append((*target, buyer if rule == "repeat_buyer" else None, "Paid"))
        return [{"LineID": i, "Entity": entity, "SaleDate": day, "CustomerID": customer, "Status": status}
                for i, (entity, day, customer, status) in enumerate(records, 1)]

    history_store = (base, other, added)[variant]
    records = [(history_store, days[0], buyer), (base, end, buyer),
               (base, start, outside), (other, mid, outside)]
    if rule != "empty_entity":
        records.append((*target, buyer if rule == "repeat_buyer" else new))
    return [{"LineID": i, "Store": store, "SaleDate": day, "Buyer": customer}
            for i, (store, day, customer) in enumerate(records, 1)]


def scenarios(task_id, seed):
    """Generate nine legal trials without reading ledger rows or candidate outcomes."""
    if task_id not in RULES:
        raise ValueError("Expected a task ID of 01, 03 or 07.")
    rng = Random(f"{task_id}/{seed}")
    pairs = []
    for variant in range(3):
        for rule in RULES[task_id]:
            origin = date(2028, 1, 1) + timedelta(days=rng.randrange(730))
            calendar = [(origin + timedelta(days=i)).isoformat() for i in range(11)]
            entities = sorted(rng.sample(["Bay", "Beacon", "Grove", "Hill", "Port", "Ridge", "Valley"], 3))
            dates = sorted(rng.sample(calendar[2:-1], 3))
            case = {"entities": entities, "calendar": calendar,
                    "left": {"entities": entities[:1], "dates": dates},
                    "right": {"entities": entities[:1], "dates": dates.copy()}}
            if task_id == "01":
                case["rows"] = _snapshots(rule, rng, variant, case)
            else:
                case["rows"] = _sales(task_id, rule, rng, variant, case)
            if not valid_pair(task_id, rule, case):
                raise ValueError(f"Invalid generated pair for task {task_id}, rule {rule}.")
            pairs.append((rule, case))
    return pairs
