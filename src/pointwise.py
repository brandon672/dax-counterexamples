"""Single-cell business contracts for the exploratory, post-hoc study.

The caller supplies one validated physical ledger, one selection and one
candidate scalar. Support describes eligibility, without computing an amount.
"""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class SelectedRows:
    table: str
    entity: str
    day: str

    def present(self, tables, selection):
        return any(row[self.entity] in selection["entities"] and row[self.day] in selection["dates"]
                   for row in tables[self.table])


@dataclass(frozen=True)
class MatchedPeriods:
    table: str
    entity: str
    day: str
    flag: str
    calendar: str
    date: str
    prior: str

    def present(self, tables, selection):
        # A prior report can be outside the selected dates. Both reports
        # must belong to the same entity, even when that entity sold nothing.
        prior = {row[self.date]: row[self.prior] for row in tables[self.calendar]}
        complete = {(r[self.entity], r[self.day]) for r in tables[self.table] if r[self.flag] == 1}
        return any(prior[d] is not None and (e, d) in complete and (e, prior[d]) in complete
                   for e in selection["entities"] for d in selection["dates"])


@dataclass(frozen=True)
class AllWindows:
    table: str
    entity: str
    window: str
    flag: str
    windows: tuple[str, ...]

    def present(self, tables, selection):
        if not self.windows:
            raise ValueError("Specify at least one qualifying window.")
        active = {(r[self.entity], r[self.window]) for r in tables[self.table] if r[self.flag] == 1}
        return any(all((e, w) in active for w in self.windows) for e in selection["entities"])


def _numeric(value):
    return type(value) is int or (type(value) is float and isfinite(value))


@dataclass(frozen=True)
class Contract:
    required_numeric: bool = False
    blank_on_empty: SelectedRows | MatchedPeriods | AllWindows | None = None
    non_negative_integer: bool = False
    numeric_range: tuple[float, float] | None = None

    def __post_init__(self):
        if self.required_numeric and self.blank_on_empty is not None:
            raise ValueError("A mandatory numeric value cannot also require BLANK.")
        if self.numeric_range is not None:
            low, high = self.numeric_range
            if not _numeric(low) or not _numeric(high) or low > high:
                raise ValueError("Expected finite ordered endpoints.")


@dataclass(frozen=True)
class Decision:
    checked: tuple[str, ...]
    violations: tuple[str, ...]


def check(contract, tables, selection, value, *, error=False):
    """Return the active checks and failures. A runtime error has no verdict.

    Numeric refinements apply only to present values. Declaring a range or
    count alone leaves BLANK legal. An empty checked tuple means abstention.
    """
    if error:
        return None
    outcomes = {}
    number = _numeric(value)
    if contract.required_numeric:
        outcomes["required_numeric"] = number
    support = contract.blank_on_empty
    if support is not None and not support.present(tables, selection):
        outcomes["blank_on_empty"] = value is None
    if value is not None and contract.non_negative_integer:
        outcomes["non_negative_integer"] = number and value >= 0 and int(value) == value
    if value is not None and contract.numeric_range is not None:
        low, high = contract.numeric_range
        outcomes["numeric_range"] = number and low <= value <= high
    return Decision(tuple(outcomes), tuple(k for k, passed in outcomes.items() if not passed))
