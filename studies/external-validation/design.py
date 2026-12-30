"""Prospective contrasts. No collection entry point or access to private labels.

Inputs to score() are checked native observations or invented unit-test cells.
Reference outcomes enter only after the alarms have been sealed.
"""
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
from statistics import mean
from unicodedata import normalize

import context_axioms as laws
import context_external
import context_policy
import context_search
import pointwise
import probe_quality
import probe_schema
import shape_cases
import shape_native


POOL_SEED = 1729
SEEDS = tuple(range(20))
BUDGETS = (1, 2, 3, 5, 8, 12, 20, 72)
FIXED = (0, 1, 2, 3, 28, 29, 30, 31, 56, 57, 58, 59)
MUTATIONS = ("date_role", "predicate", "grain", "clear_axis", "scope", "blank_zero")


def rank(*parts):
    """A public tie breaker. The inputs never include a verdict."""
    key = "\x1f".join(normalize("NFC", s).casefold() for s in ("ext-v1", *parts))
    return sha256(key.encode()).hexdigest()


def select(candidates, registry):
    """Input is a blinded, deduplicated census of eligible task IDs, before B/C/D."""
    tasks = defaultdict(list)
    for source, task in candidates:
        if source not in registry or not task.strip() or task in tasks[source]:
            raise ValueError("Expected registered sources and distinct task identifiers.")
        tasks[source].append(task)
    families = [s for s in registry if tasks[s]][:5]
    order = {s: sorted(tasks[s], key=lambda t: rank(s, t)) for s in families}
    return [(s, order[s][i]) for i in range(10) for s in families if i < len(order[s])][:40]


def mutation(source, task, applicable):
    """Choose before the edit is compiled or tested. No retries for equivalent edits."""
    if set(applicable) - set(MUTATIONS):
        raise ValueError("Unregistered operator.")
    return min(applicable, key=lambda op: rank(source, task, op), default=None)


def baseline(spec):
    """Build once per task. Candidate conditions cannot affect the locked ordinary panel."""
    return probe_schema.pool(spec, POOL_SEED)


def conditioned(spec, expression, base):
    """The caller can record a failed RQ2 arm without losing the baseline."""
    aware, analysis = context_external.inputs(spec, expression, POOL_SEED, "conditioned-v1")
    if (len(base) != 72 or len(aware) != 72
            or [(op, c["axiom"]) for op, c in base] != [(op, c["axiom"]) for op, c in aware]):
        raise ValueError("Unpaired input schedules.")
    return aware, analysis


def matrix(spec, base):
    """Six replacement slots after six shared probes. No outputs influence pairing."""
    model = probe_schema.contract(spec)
    patterns = shape_cases.patterns(spec, model)
    if not patterns or laws.IDLE not in probe_schema.bindings(spec["axioms"]):
        return []
    pairs = []
    for i, (_, case) in enumerate(base):
        if case["axiom"] != laws.IDLE or i in FIXED:
            continue
        layout = patterns[len(pairs) % len(patterns)]
        grouped = shape_cases.build(spec, model, case["tables"], case["left"], layout)
        anchor = shape_cases.validate(spec, model, grouped)
        extended = deepcopy(anchor)
        for axis in anchor:
            extended[axis].extend(v for v in case["right"][axis] if v not in case["left"][axis])
        scalar = dict(tables=case["tables"], left=anchor, right=extended, axiom=laws.IDLE)
        probe_schema.case_binding(spec, scalar)
        pairs.append((scalar, grouped))
        if len(pairs) == 6:
            return pairs
    return []


def panels(ordinary, conditioned, controls=(), grouped=(), *, planned_matrix):
    """Build the 12-slot comparisons from scored receipts without adaptive stopping."""
    if type(planned_matrix) is not bool or (not planned_matrix and (controls or grouped)):
        raise ValueError("Matrix declaration conflicts with the schedule.")
    if planned_matrix and not grouped and not controls:
        raise ValueError("A planned matrix panel cannot fall back to ordinary slots.")

    def assemble(records, keys, tail=()):
        if records is None:
            return None
        try:
            slots = [records[i] for i in keys] + list(tail)
        except (KeyError, IndexError):
            return None
        return panel(slots) if len(slots) == 12 and None not in slots else None

    fixed = assemble(ordinary, FIXED)
    mixed = assemble(ordinary, FIXED[:6], grouped) if planned_matrix else None
    return dict(primary=mixed if planned_matrix else fixed, baseline=fixed,
                conditioned=assemble(conditioned, FIXED),
                filters=assemble(ordinary, FIXED[:6], controls) if planned_matrix else None,
                matrix=mixed)


def coverage(spec, pool, analysis, observed, generator):
    """The denominator stays fixed even if outputs happen to be constant."""
    steps = [dict(observed[i], index=i) for i in FIXED]
    return probe_quality.diagnose(spec, analysis, pool, steps, generator)


def orders(spec, expression, base, observations):
    """Policies receive only scalar values, failure flags and visible row IDs."""
    descriptors = context_policy.descriptors(base)
    applicable = [probe_schema.law(spec, case) for _, case in base]
    priors = context_policy.priors(probe_schema.contract(spec), expression)

    def observe(i):
        return context_search.project_observation(observations[i]["cells"])

    for strategy in context_policy.STRATEGIES:
        for seed in SEEDS:
            visits = context_search.online_search(strategy, descriptors, applicable, observe, seed, priors)
            yield strategy, seed, tuple(i for i, _ in visits)


@dataclass(frozen=True)
class Alarm:
    scalar: bool
    ordinary: bool
    matrix: bool
    raw_relation: bool
    width: int
    scalar_checks: int
    error: bool
    abstain: bool


def _views(spec, case):
    if "groups" in case:
        target = shape_cases.validate(spec, probe_schema.contract(spec), case)
        return [target, target]
    probe_schema.case_binding(spec, case)
    return [case[k] for k in (("a", "b", "union") if "union" in case else ("left", "right"))]


def _selected_keys(spec, selection, support):
    # SelectedRows only represents a direct, unconditional current-window contract.
    if not isinstance(support, pointwise.SelectedRows):
        return selection
    model = probe_schema.contract(spec)
    links = [r for r in model["relationships"] if r["fromTable"] == support.table]
    if (len(links) != 2 or any(not r["active"] or r["crossFilteringBehavior"] != "oneDirection"
                               for r in links)):
        raise ValueError("SelectedRows needs two plain active joins.")
    converted = {}
    for (dim, axis), role, fk in zip(model["axes"], ("entities", "dates"),
                                     (support.entity, support.day), strict=True):
        link = next(r for r in links if r["toTable"] == dim)
        if fk != link["fromColumn"]:
            raise ValueError("Support column does not match the declared role.")
        converted[role] = [probe_schema._join_value(v, axis, link["toColumn"]) for v in selection[role]]
    return converted


def score(spec, case, cells, contract, *, numeric_on_support=False):
    """P, F and G on identical cells. Keep raw alarms for the overlap audit."""
    grouped = "groups" in case
    views = _views(spec, case)
    values = [c["actual"] for c in cells]
    errors = [c["error"] for c in cells]
    law = laws.Law("pair_invariance", tolerance=laws.TOLERANCE) if grouped else probe_schema.law(spec, case)
    state = laws.check(law, values, errors)
    if grouped:
        state = shape_native.classify(cells, applicable=True)
    if numeric_on_support and not isinstance(contract.blank_on_empty, pointwise.SelectedRows):
        raise ValueError("A two-sided rule needs certified direct row support.")
    checked = []
    for view, cell in zip(views, cells, strict=True):
        selection = _selected_keys(spec, view, contract.blank_on_empty)
        active = contract
        if numeric_on_support and contract.blank_on_empty.present(case["tables"], selection):
            active = pointwise.Contract(required_numeric=True, numeric_range=contract.numeric_range,
                                        non_negative_integer=contract.non_negative_integer)
        checked.append(pointwise.check(active, case["tables"], selection,
                                       cell["actual"], error=cell["error"]))
    scalar = any(d and d.violations for d in checked)
    raw = state == "metamorphic_violation"
    # A triad's BLANK test and a count's integrality test are unary predicates.
    proper = all(v is not None for v in values)
    if proper and case["axiom"] == laws.COUNT:
        proper = all(v >= 0 and v == int(v) for v in values)
    relational = raw and proper
    return Alarm(scalar, relational and not grouped, relational and grouped, raw, len(cells),
                 sum(bool(d and d.checked) for d in checked), any(errors), state == "inapplicable")


def panel(slots):
    """Classify an entire 12-request panel, including failures after the first hit."""
    if len(slots) != 12:
        raise ValueError("Incomplete panel. Report attrition, do not shorten the denominator.")
    p, f, g = (any(getattr(a, field) for a in slots) for field in ("scalar", "ordinary", "matrix"))
    complete = not any(a.error or a.abstain for a in slots)
    # An unchecked cell cannot certify passage of the scalar screen.
    eligible = complete and not p and all(a.scalar_checks == a.width for a in slots)
    return dict(P=p, F=f, G=g, union=p or f or g, raw=any(a.raw_relation for a in slots),
                complete=complete, residual=eligible,
                unique=eligible and (f or g))


def curve(alarms, order, detector):
    if detector not in ("P", "F", "PF") or sorted(order) != list(range(72)) or len(alarms) != 72:
        raise ValueError("Expected one full ordinary permutation and P, F or PF.")
    first = next((j for j, i in enumerate(order, 1)
                  if ("P" in detector and alarms[i].scalar)
                  or ("F" in detector and alarms[i].ordinary)), None)
    return dict(first=first, hit=[int(first is not None and first <= k) for k in BUDGETS],
                cost12=min(first or 13, 13), cost72=first or 73,
                area=(73 - first) / 72 if first else 0.0)


def primary(rows):
    """Join locked C labels only after detection. No substitute stratum for an empty set."""
    seen, groups = set(), defaultdict(list)
    provisional = 0
    for family, task, stratum, label, result, confirmation in rows:
        if stratum != "C":
            continue
        if (family, task) in seen:
            raise ValueError("Duplicate first draft.")
        seen.add((family, task))
        if confirmation not in ("confirmed", "rejected", "unresolved", "no_witness"):
            raise ValueError("Unknown independent witness disposition.")
        if label == "semantic_fault" and result and result["residual"]:
            if result["unique"] == (confirmation == "no_witness"):
                raise ValueError("Record the first relational witness once, or no witness.")
            provisional += int(result["unique"])
            groups[family].append(int(confirmation == "confirmed"))
    rates = {family: mean(v) for family, v in groups.items()}
    return dict(provisional=provisional, confirmed=sum(map(sum, groups.values())),
                residual=sum(map(len, groups.values())),
                families=rates, macro=mean(rates.values()) if rates else None,
                omit={f: mean(v for k, v in rates.items() if k != f) if len(rates) > 1 else None
                      for f in rates})


def paired(rows):
    """Rows within ONE stratum: family, task, left value, right value or None for NA."""
    groups = defaultdict(list)
    omitted = 0
    seen = set()
    for family, task, x, y in rows:
        if (family, task) in seen:
            raise ValueError("Average seeds within task first.")
        seen.add((family, task))
        if x is None or y is None:
            omitted += 1
        else:
            groups[family].append(y - x)
    means = {k: mean(v) for k, v in groups.items()}
    return dict(pairs=len(seen) - omitted, incomplete=omitted,
                higher=sum(d > 0 for values in groups.values() for d in values),
                lower=sum(d < 0 for values in groups.values() for d in values),
                families=means, macro=mean(means.values()) if means else None,
                omit={f: mean(v for k, v in means.items() if k != f) if len(means) > 1 else None
                      for f in means})
