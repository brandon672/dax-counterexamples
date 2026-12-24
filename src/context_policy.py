"""Schedule probes one at a time so replay follows the same choices as a live run.

Each ask reserves one probe. A consistent result can inform the next choice
via tell, while skip charges the visit without adding a sensitivity signal.
"""
from dataclasses import dataclass
from itertools import combinations
from math import isfinite, log1p, sqrt
from random import Random

from context_axioms import BOUNDS, COUNT, UPPER
from context_risk import AXIS_FAMILIES, DATE, EMPTY, ENTITY, GRAIN, IDLE_DATE, IDLE_ENTITY, WINDOW, prioritize


STRATEGIES = ("random", "round_robin", "static_ast", "adaptive")
OPERATORS = {
    "F1_idle_entity": (IDLE_ENTITY,),
    "F2_idle_date": (IDLE_DATE, DATE),
    "F3_entity_split_merge": (ENTITY, GRAIN),
    "F4_date_split_merge": (DATE, GRAIN),
    "F5_empty_and_zero_boundary": (EMPTY,),
    "F6_relation_and_window_decoy": (WINDOW, GRAIN),
}


def priors(schema_contract, expression):
    """One pseudo-observation per operator, normalized by the ordinal scale maximum."""
    signals = prioritize(schema_contract, expression, AXIS_FAMILIES)
    scores = {item["family"]: item["score"] for item in signals}
    return {op: max(scores[f] for f in links) / 3 for op, links in OPERATORS.items()}


@dataclass(frozen=True)
class Descriptor:
    operator: str
    law: str
    narrow: float
    contrast: float
    extreme: float


def _profile(tables, choice):
    # A measure can switch date relationships. Counting matches on either
    # date gives a rough overlap estimate before we query Tabular.
    entities, dates = set(choice["entities"]), set(choice["dates"])
    tokens, signs = set(), set()
    for rows in tables.values():
        for row in rows:
            if entities.isdisjoint(row.values()) or dates.isdisjoint(row.values()):
                continue
            for key, value in row.items():
                if value is None:
                    continue
                if key.lower().endswith("id") or isinstance(value, str):
                    if value not in entities:
                        tokens.add((key, value))
                elif isinstance(value, (float, int)) and value:
                    signs.add(value > 0)
    return tokens, signs, len(entities) * len(dates)


def descriptors(pool):
    """Summarize selection size, overlap and sign changes for ranking within a family."""
    result = []
    for op, case in pool:
        a, b = ("a", "b") if "union" in case else ("left", "right")
        left, ls, x = _profile(case["tables"], case[a])
        right, rs, y = _profile(case.get("right_tables", case["tables"]), case[b])
        overlap = len(left & right) / max(1, len(left | right))
        signs = float(len(ls | rs) == 2)
        skew = abs(x - y) / (x + y)
        # A wider token change suggests contrast. Partitions may instead share
        # many dates or identifiers, making a tight bound worth retesting.
        result.append(Descriptor(op, case["axiom"], 1 / min(x, y),
                                 max(signs, 1 - overlap), max(signs, overlap, skew)))
    return tuple(result)


def _tightness(law, values):
    """One at the inequality boundary, zero at the center of a two-sided interval."""
    if law not in (COUNT, BOUNDS, UPPER) or None in values:
        return 0.0
    a, b, merged = values
    if law == UPPER:
        scale = max(abs(a) + abs(b), abs(merged))
        margin = (a + b - merged) / scale if scale else 0
    else:
        lo, hi = (max(a, b), a + b) if law == COUNT else (min(a, b), max(a, b))
        margin = 2 * min(merged - lo, hi - merged) / (hi - lo) if hi > lo else 0
    return max(0.0, min(1.0, 1 - margin))


def _signals(law, values, row_ids):
    boundary = float(any(v in (None, 0) for v in values))
    sensitivity = 0.0
    for (x, u), (y, v) in combinations(zip(values, map(frozenset, row_ids)), 2):
        if u == v:
            score = float(x in (None, 0) or y in (None, 0))
        elif x == y or None in (x, y):
            score = 1.0
        else:
            score = min(1.0, abs(x - y) / max(abs(x), abs(y)))
        sensitivity = max(sensitivity, score)
    return boundary, sensitivity, _tightness(law, values)


class Scheduler:
    """Use a common shuffle for paired runs and break family ties by seed."""

    def __init__(self, strategy, descriptors, seed, priors=None):
        if strategy not in STRATEGIES or type(seed) is not int:
            raise ValueError("Expected a known strategy and integer seed.")
        self.strategy = strategy
        self.items = tuple(descriptors)
        order = list(range(len(self.items)))
        Random(seed).shuffle(order)
        # Use an independent stream so pool length and missing families cannot
        # change the relative tie order. max() keeps the first tied dictionary key.
        ring = list(OPERATORS)
        Random(f"families:{seed}").shuffle(ring)
        self.groups = {op: [] for op in ring}
        for i in order:
            self.groups[self.items[i].operator].append(i)
        if strategy == "random":
            self.groups = {"all": order}
        self.groups = {op: group for op, group in self.groups.items() if group}
        self.visits = dict.fromkeys(self.groups, 0)
        self.reward = dict.fromkeys(self.groups, 0.0)
        if strategy in ("static_ast", "adaptive"):
            if priors is None or any(not 0 <= priors[op] <= 1 for op in self.groups):
                raise ValueError("One normalized prior per active operator is required.")
            self.prior = {op: priors[op] for op in self.groups}
        self.t = 0
        self.last = None
        self.pending = None
        self.signals = (0.0, 0.0, 0.0)

    def _score(self, op):
        n = self.visits[op]
        if self.strategy in ("random", "round_robin"):
            return -n
        if self.strategy == "static_ast":
            # Tied families take turns so the first one cannot spend the whole budget.
            return self.prior[op], -n
        boundary, sensitivity, tight = self.signals
        transfer = boundary if {IDLE_ENTITY, IDLE_DATE, EMPTY}.intersection(OPERATORS[op]) else sensitivity
        if op == self.last:
            transfer = max(transfer, tight)
        # The prior counts as one observation. Its influence fades with visits,
        # while the transfer term carries just the most recent probe's signals.
        return ((self.prior[op] + self.reward[op]) / (1 + n)
                + transfer + sqrt(2 * log1p(self.t) / (1 + n)))

    def _affinity(self, index):
        item = self.items[index]
        a, b, c = self.signals
        return max(a * item.narrow, b * item.contrast, c * item.extreme)

    def ask(self):
        if self.pending is not None:
            raise RuntimeError("Resolve the pending probe before asking again.")
        if not self.groups:
            raise StopIteration
        op = max(self.groups, key=self._score)
        group = self.groups[op]
        index = max(group, key=self._affinity) if self.strategy == "adaptive" else group[0]
        group.remove(index)
        if not group:
            del self.groups[op]
        self.pending = op, index
        return index

    def _finish(self, signals):
        op, _ = self.pending
        self.t += 1
        self.visits[op] += 1
        self.reward[op] += max(signals)
        self.last, self.signals = op, signals
        self.pending = None

    def skip(self):
        """Count the visit when a result supplies no feedback to the policy."""
        if self.pending is None:
            raise RuntimeError("No pending probe.")
        self._finish((0.0, 0.0, 0.0))

    def tell(self, values, row_ids):
        if self.pending is None:
            raise RuntimeError("No pending probe.")
        if self.strategy != "adaptive":
            self.skip()
            return
        if (len(values) not in (2, 3) or len(values) != len(row_ids)
                or any(v is not None and (type(v) not in (int, float) or not isfinite(v)) for v in values)
                or any(type(i) is not int for rows in row_ids for i in rows)):
            raise ValueError("Expected candidate scalars and visible row identifiers.")
        _, index = self.pending
        self._finish(_signals(self.items[index].law, values, row_ids))
