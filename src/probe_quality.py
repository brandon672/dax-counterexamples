"""Input diversity in executed probes, prior to evaluation of the measure.

Fact row IDs have already been checked against Tabular's outer filter context.
CALCULATE can replace that filter, and even a matching row offers no evidence
that the engine visited a particular expression branch.
"""
from collections import Counter

import dax_conditions as conditions
import probe_schema


def _visible(model, spec, case, side, cell):
    choice = case[side]
    tables = case["tables"]
    axes, _ = probe_schema._visibility(model, spec["keys"], tables, choice)
    rows = {}
    for (table, col), axis in zip(model["axes"], ("entities", "dates")):
        rows[table] = [r for r in tables[table] if r[col] in axes[axis]]
    for table, key in spec["keys"].items():
        ids = cell["visible_by_table"][table]
        rows[table] = [r for r in tables[table] if r[key] in ids]
    return rows, axes, any(cell["visible_by_table"].values())


def _boundary(model, atom):
    kind = model["schema"][atom["table"]][atom["column"]]
    return (kind in ("double", "decimal", "int64", "dateTime")
            and atom["op"] in ("=", "==", "<>", "<", ">", "<=", ">=")
            and len(atom["values"]) == 1 and atom["values"][0] is not None)


def diagnose(spec, analysis, pool, steps, generator):
    """Describe only queried sides, excluding the unused pool and shrink attempts."""
    model = probe_schema.contract(spec)
    return _summarize(model, analysis, pool, steps, generator,
                      lambda case, side, cell: _visible(model, spec, case, side, cell))


def fixed_inputs(tid, expression, pool, steps):
    """Read the existing benchmark selections without changing a single request."""
    from context_native import schema_contract, visible_rows
    model = schema_contract(tid)
    fact = model["measure_table"]
    analysis = conditions.analyze(model, expression)
    bindings = dict(model["axes"])
    unavailable = {a["table"] for a in analysis["atoms"]} - {fact, *bindings}
    if unavailable:
        analysis["unsupported"].append("Outer visibility not recorded for " + ", ".join(sorted(unavailable)) + ".")
        analysis["atoms"] = [a for a in analysis["atoms"] if a["table"] not in unavailable]
        analysis["predicate"] = None

    def baseline(case, side, cell):
        tables = case.get("right_tables", case["tables"]) if side == "right" else case["tables"]
        choice = case[side]
        rows = {fact: visible_rows(tid, dict(tables=tables, **{side: choice}), side)}
        for (table, col), axis in zip(model["axes"], ("entities", "dates")):
            rows[table] = [r for r in tables[table] if r[col] in choice[axis]]
        return rows, choice, bool(cell["visible_rows"])

    return _summarize(model, analysis, pool, steps, "fixed-v1", baseline)


def _summarize(model, analysis, pool, steps, generator, view):
    atoms = analysis["atoms"]
    tree = analysis["predicate"]
    tables = {a["table"] for a in atoms}
    joint = tree is not None and len(tables) == 1
    column_stats = [dict(text=a["text"], yes=0, no=0, unknown=0) for a in atoms]
    bounds = {i: dict(text=a["text"], below=0, equal=0, above=0)
              for i, a in enumerate(atoms) if _boundary(model, a)}
    outputs, filters, shapes = set(), set(), Counter()
    counts = Counter()
    for step in steps:
        op, case = pool[step["index"]]
        sides = ("a", "b", "union") if "union" in case else ("left", "right")
        for side, cell in zip(sides, step["cells"], strict=True):
            visible, axes, nonempty = view(case, side, cell)
            counts["contexts"] += 1
            counts["nonempty"] += nonempty
            if cell["error"]:
                counts["errors"] += 1
            else:
                outputs.add(cell["actual"])
            outer = cell.get("selection", case[side])
            filters.add(tuple(tuple(sorted(outer[k])) for k in ("entities", "dates")))
            shape = (op, side, len(axes["entities"]), len(axes["dates"]))
            shapes[shape] += 1
            per_atom = []
            for i, atom in enumerate(atoms):
                flags = []
                for row in visible[atom["table"]]:
                    value = row[atom["column"]]
                    flag = conditions.test(atom, value)
                    flags.append(flag)
                    column_stats[i][{True: "yes", False: "no", None: "unknown"}[flag]] += 1
                    if i in bounds and value is not None and flag is not None:
                        threshold = atom["values"][0]
                        band = "below" if value < threshold else "above" if value > threshold else "equal"
                        bounds[i][band] += 1
                per_atom.append(flags)
            if joint:
                # Transpose observations by row. Hits in separate rows cannot
                # establish a conjunction, even in the same outer selection.
                matches = [conditions.evaluate(tree, flags) for flags in zip(*per_atom, strict=True)]
                if True in matches:
                    counts["eligible"] += 1
                elif None in matches:
                    counts["unknown_contexts"] += 1
    reasons, gaps = [], []
    for item in column_stats:
        text = item["text"]
        if not item["yes"]:
            # A false atom can satisfy NOT, or a different operand can win an OR.
            issues = reasons if joint and not counts["eligible"] else gaps
            issues.append(f"No visible row confirmed true for {text}.")
        elif not item["no"]:
            gaps.append(f"No visible row confirmed false for {text}.")
        if item["unknown"]:
            gaps.append(f"Some comparisons for {text} were indeterminate.")
    if joint and not counts["eligible"] and (all(c["yes"] for c in column_stats) or tree != 0):
        reasons.append("No visible row satisfied the complete extracted predicate.")
    if not counts["nonempty"]:
        reasons.append("No fact rows were visible in the tested contexts.")
    if counts["errors"]:
        reasons.append("Some evaluations failed.")
    if len(outputs) == 1:
        reasons.append("The output was constant on these inputs. A constant may be intentional.")
    if analysis["unsupported"] or (atoms and not joint):
        reasons.append("Some row filters could not be assessed together.")
    if any(not b[k] for b in bounds.values() for k in ("below", "equal", "above")):
        gaps.append("At least one threshold lacks observations below, at or above it.")
    level = "Low" if reasons else "Moderate" if gaps else "Informative"
    return dict(generator=generator, level=level, reasons=reasons + gaps, conditions=column_stats,
                boundaries=list(bounds.values()), unsupported=analysis["unsupported"],
                eligible=counts["eligible"] if joint else None,
                unknown_contexts=counts["unknown_contexts"] if joint else None,
                nonempty=counts["nonempty"], contexts=counts["contexts"], errors=counts["errors"],
                distinct_outputs=len(outputs), states=len(shapes), selections=len(filters),
                groups=[dict(operator=k[0], side=k[1], entities=k[2], dates=k[3], observations=n)
                        for k, n in sorted(shapes.items())])
