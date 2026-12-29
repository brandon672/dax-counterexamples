"""Opt-in comparisons between a matrix cell and a slicer with the same members.

The matrix keeps its outer selection. The scalar side receives the intersection
of that selection and the active grouping values, including *all* leaves of a
parent at a subtotal. Tabular still has to confirm both sides' effective members.
"""
from copy import deepcopy

import probe_schema as schema
from probe_schema import _require


GROUPING = "grouping_invariance"
SUBTOTAL = "subtotal_consistency"
HIERARCHY = "hierarchy_rollup_consistency"
LAWS = (GROUPING, SUBTOTAL, HIERARCHY)


def validate_options(spec, model):
    laws = spec.get("query_axioms", [])
    _require(isinstance(laws, list) and len(laws) <= len(LAWS)
             and all(isinstance(law, str) and law in LAWS for law in laws)
             and len(set(laws)) == len(laws), "Choose distinct query axioms from " + ", ".join(LAWS) + ".")
    if "hierarchy" not in spec:
        _require(HIERARCHY not in laws, "Hierarchy rollups require a declared hierarchy.")
        return
    levels = spec["hierarchy"]
    _require(isinstance(levels, list) and 2 <= len(levels) <= 4
             and all(isinstance(ref, list) and len(ref) == 2 and all(isinstance(s, str) for s in ref)
                     for ref in levels), "Use two to four hierarchy levels as [table, column] pairs.")
    leaf = tuple(levels[-1])
    _require(leaf in model["axes"] and len({tuple(ref) for ref in levels}) == len(levels)
             and all(table == leaf[0] and model["schema"][table].get(col) == "string"
                     for table, col in levels[:-1]),
             "Use distinct string parent columns and finish with the entity or date axis of that dimension.")


def patterns(spec, model):
    """Each entry gives the law, ordered grouping fields and trailing rollup count."""
    validate_options(spec, model)
    laws = spec.get("query_axioms", [])
    entity, day = model["axes"]
    result = []
    if GROUPING in laws:
        result.extend((GROUPING, [list(field) for field in fields], 0)
                      for fields in ((entity,), (day,), (entity, day)))
    if SUBTOTAL in laws:
        result.extend((SUBTOTAL, [list(field) for field in fields], n)
                      for fields, n in (((entity, day), 1), ((day, entity), 1), ((entity, day), 2)))
    if HIERARCHY in laws:
        levels = spec["hierarchy"]
        result.extend((HIERARCHY, deepcopy(levels), n) for n in reversed(range(len(levels))))
    return result


def _check_groups(spec, model, law, groups):
    _require(isinstance(law, str) and law in spec.get("query_axioms", []), "Undeclared query axiom.")
    _require(isinstance(groups, list) and 1 <= len(groups) <= 4, "Keep at least one grouping field.")
    fields, active, rolled = [], {}, False
    for g in groups:
        _require(isinstance(g, dict) and g.keys() == {"table", "column", "rolled", "value"}
                 and isinstance(g["table"], str) and isinstance(g["column"], str)
                 and type(g["rolled"]) is bool, "Malformed grouping field.")
        key = g["table"], g["column"]
        _require(key not in fields, "Use each grouping field once.")
        fields.append(key)
        if g["rolled"]:
            _require(g["value"] is None, "A rolled field has no selected group value.")
            rolled = True
        else:
            _require(not rolled and isinstance(g["value"], str), "Rolled fields must form a suffix.")
            active[key] = g["value"]
    if law == HIERARCHY:
        # Deleting an intermediate level is legal. Reordering levels or changing
        # a parent subtotal into a grand total changes the comparison.
        levels = [tuple(ref) for ref in spec["hierarchy"]]
        _require(len(fields) >= 2 and active and fields == [ref for ref in levels if ref in fields],
                 "Keep an active parent and at least two declared hierarchy levels in order.")
    else:
        _require(all(ref in model["axes"] for ref in fields), "Choose only dimension axes for this query axiom.")
        _require(rolled == (law == SUBTOTAL), "Only subtotal comparisons require a rolled field.")
    return active


def _check_selection(spec, model, tables, selection):
    members = schema._validate_rows(spec, model, tables)
    _require(isinstance(selection, dict) and selection.keys() == members.keys(), "Select both filter axes.")
    for axis, allowed in members.items():
        selected = selection[axis]
        _require(isinstance(selected, list) and selected
                 and all(isinstance(v, str) and v in allowed for v in selected)
                 and len(selected) == len(set(selected)), "Select distinct existing members of each axis.")


def validate(spec, model, case):
    """Recompute the slicer target even for a trial that dropped a grouping field."""
    validate_options(spec, model)
    _require(isinstance(case, dict) and case.keys() == {"tables", "selection", "groups", "axiom"},
             "Expected a query-shape case.")
    active = _check_groups(spec, model, case["axiom"], case["groups"])
    tables, selection = case["tables"], case["selection"]
    _check_selection(spec, model, tables, selection)
    target = {}
    for axis, (table, leaf) in zip(("entities", "dates"), model["axes"]):
        # Parent labels can repeat with different casing. Match the same
        # case-folding used for keys and native cardinality checks.
        constraints = [(col, val.casefold()) for (dim, col), val in active.items() if dim == table]
        members = {row[leaf] for row in tables[table]
                   if all(row[col].casefold() == val for col, val in constraints)}
        target[axis] = [v for v in selection[axis] if v in members]
        _require(target[axis], "The active group is outside the selection.")
    effective, ids = schema._visibility(model, spec["keys"], tables, target)
    _require(all(effective.values()) and any(ids.values()), "The target needs visible members and a visible fact.")
    return target


def build(spec, model, tables, selection, pattern):
    """Anchor every active field on the same fact to avoid empty Cartesian groups."""
    validate_options(spec, model)
    _check_selection(spec, model, tables, selection)
    law, fields, n = pattern
    _require(type(n) is int and 0 <= n <= len(fields), "Invalid rollup depth.")
    _, ids = schema._visibility(model, spec["keys"], tables, selection)
    facts = sorted(spec["keys"], key=lambda t: (t != model["measure_table"], t))
    fact = next((t for t in facts if ids[t]), None)
    _require(fact, "No visible fact can anchor a matrix cell.")
    row = next(r for r in tables[fact] if r[spec["keys"][fact]] in ids[fact])
    anchors = {}
    for link in model["relationships"]:
        if link["active"] and link["fromTable"] == fact:
            dim = link["toTable"]
            anchors[dim] = next(r for r in tables[dim] if r[link["toColumn"]] == row[link["fromColumn"]])
    groups = []
    for i, (table, col) in enumerate(fields):
        _require(table in anchors and col in anchors[table], "Grouping requires a dimension column.")
        rolled = i >= len(fields) - n
        groups.append(dict(table=table, column=col, rolled=rolled, value=None if rolled else anchors[table][col]))
    case = dict(tables=deepcopy(tables), axiom=law, selection=deepcopy(selection), groups=groups)
    validate(spec, model, case)
    return case


def pool(spec, model, ordinary):
    schedule = patterns(spec, model)
    if not schedule:
        return []
    result = []
    for i, (_, source) in enumerate(ordinary):
        # Rotate across blocks so that a fixed pattern is not permanently
        # paired with the same singleton or multi-member slicer width.
        block, offset = divmod(i, len(schedule))
        pattern = schedule[(block + offset) % len(schedule)]
        selected = source["union"] if "union" in source else source["left"]
        result.append(build(spec, model, source["tables"], selected, pattern))
    return result
