"""Deterministic, unranked context pools and the historical pair replay adapter."""

from copy import deepcopy
from datetime import date, timedelta
from random import Random

from context_axioms import POOL_CONTRACTS, partition_axis
from context_native import validate_case, visible_rows
from context_risk import DATE, EMPTY, ENTITY, GRAIN, IDLE, WINDOW
from daxlab import input_hash
import scenario_advanced
import scenario_core


# Metadata only. The generator never calls the risk scorer.
OPERATORS = {
    "F1_idle_entity": (IDLE, ENTITY),
    "F2_idle_date": (IDLE, DATE),
    "F3_entity_split_merge": (ENTITY, GRAIN),
    "F4_date_split_merge": (DATE, GRAIN),
    "F5_empty_and_zero_boundary": (EMPTY,),
    "F6_relation_and_window_decoy": (WINDOW, GRAIN),
}


def scenario_hash(case, *, structural=False):
    """Ignore law labels, row/selection order and exchange of the two parts.

    The second fingerprint also abstracts identifiers by their ledger roles,
    dates by calendar position and amounts by sign. Preserve repeat purchases,
    flags, nulls, history, both physical states and all selected memberships.
    """
    tables = case["tables"]
    # Assign roles by first fact occurrence, independent of the E row order.
    grain = ("LineID", "PaymentID", "SnapshotID")
    rows = next((rs for rs in tables.values() if rs and any(k in rs[0] for k in grain)), [])
    ordered = sorted(rows, key=lambda r: tuple(r.get(k) for k in grain))
    active = [r.get("Entity", r.get("Store")) for r in ordered]
    members = sorted(r["Entity"] for r in tables["E"])
    stores = {s: i for i, s in enumerate(dict.fromkeys(active + members))}
    dates = {d: i for i, d in enumerate(sorted(r["Date"] for r in tables["D"]))}
    identifiers = {}

    def encode(key, value):
        if not structural or value is None:
            return value
        if key in ("Entity", "Store"):
            return stores[value]
        if key.endswith("Date") or key in ("Opened", "Delivered"):
            return dates[value]
        if key in ("Balance", "Amount", "Revenue", "Cost"):
            return (value > 0) - (value < 0)
        if key in ("Buyer", "CustomerID", "OrderID"):
            return identifiers.setdefault((key, value), len(identifiers))
        return value

    def normalize(data):
        result = {}
        for table, rows in data.items():
            ordered = sorted(rows, key=lambda r: tuple(r.get(k) for k in grain))
            records = [{k: encode(k, v) for k, v in r.items() if not structural or k not in grain}
                       for r in ordered]
            result[table] = sorted(records, key=lambda r: tuple((k, str(r[k])) for k in sorted(r)))
        return result

    def choice(side):
        view = case[side]
        return (sorted(encode("Entity", s) for s in view["entities"]),
                sorted(encode("Date", d) for d in view["dates"]))

    payload = {"tables": normalize(tables)}
    if "right_tables" in case:
        payload["right_tables"] = normalize(case["right_tables"])
    if "union" in case:
        payload["parts"] = sorted((choice("a"), choice("b")))
        payload["union"] = choice("union")
    else:
        payload["pair"] = [choice("left"), choice("right")]
    return input_hash(payload)


def scenarios(task_id, seed):
    """Return independent (operator, case) pairs. No formula or observed value is an input."""
    if task_id not in POOL_CONTRACTS or type(seed) is not int:
        raise ValueError("Expected a supported indicator and an integer seed.")
    generate = scenario_core.proposals if task_id <= "05" else scenario_advanced.proposals
    result, inputs, shapes = [], set(), set()
    for number, case in generate(task_id, seed):
        validate_case(task_id, case)
        if number not in range(1, len(OPERATORS) + 1):
            raise ValueError("Unknown operator.")
        if "union" in case:
            axis = partition_axis(case["a"], case["b"], case["union"])
            if number != (3 if axis == "entities" else 4):
                raise ValueError("Operator and partition axis disagree.")
        elif number in (3, 4):
            raise ValueError("A split operator needs a triad.")
        key = scenario_hash(case)
        shape = scenario_hash(case, structural=True)
        if key in inputs or shape in shapes:
            continue
        inputs.add(key)
        shapes.add(shape)
        result.append((tuple(OPERATORS)[number - 1], deepcopy(case)))
    if not 60 <= len(result) <= 90:
        raise ValueError(f"Unexpected pool size for {task_id}: {len(result)} distinct inputs.")
    return result


# Frozen compact pairs for the original search traces and deletion predicate.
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


def legacy_pairs(task_id, seed):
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
