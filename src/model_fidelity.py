"""Project one dependency closure onto a synthetic star and explain exclusions.

Source partitions, roles and connection metadata never enter an engine request.
A successful projection says nothing about the source data or a measure's business rule.
"""
from collections import Counter
import json

from dax_input import format_measure
import measure_graph
import pbi_import as pbi
from probe_schema import contract


def validate_measures(spec):
    """Internal measures have a smaller public surface than a TMSL measure object."""
    items = spec["measures"]
    if not isinstance(items, list) or len(items) > 128:
        raise ValueError("Use a list of at most 128 dependent measures.")
    seen = {"candidate"}
    for item in items:
        if not isinstance(item, dict) or set(item) != {"name", "table", "expression"}:
            raise ValueError("Each dependent measure needs only name, table and expression.")
        name, table, text = item["name"], item["table"], item["expression"]
        if (not isinstance(name, str) or not 0 < len(name) <= 512 or not name.isprintable()
                or name.strip() != name or name.casefold() in seen
                or not isinstance(table, str) or table not in spec["schema"]
                or name.casefold() in {c.casefold() for c in spec["schema"][table]}
                or not isinstance(text, str) or not text.strip() or "\x00" in text
                or len(text.encode("utf-16-le")) > 131072):
            raise ValueError("Invalid dependent measure name, expression or home table.")
        seen.add(name.casefold())


def counts(nodes):
    reasons = Counter()
    for node in nodes:
        reasons.update({msg.partition(":")[0] for msg in node["issues"]})
    return dict(total=len(nodes), extracted=sum(bool(m["expression"]) for m in nodes),
                parsed=sum(m["parsed"] for m in nodes),
                reconstructable=sum(m["schema"] is not None for m in nodes),
                executed=None, eligible=None, tested=None, unsupported=dict(sorted(reasons.items())))


def _endpoints(link):
    return tuple(link[k].casefold() for k in ("fromTable", "fromColumn", "toTable", "toColumn"))


def _check_paths(doc, tables, spec, node):
    included = {_endpoints(r) for r in spec["relationships"]}
    kept = {t.casefold() for t in spec["schema"]}
    omitted = set()
    for i, link in enumerate(doc.get("relationships", [])):
        a, b = (pbi._name(link, side + "Table").casefold() for side in ("from", "to"))
        if a.startswith(pbi._AUTO_DATE) or b.startswith(pbi._AUTO_DATE):
            if i in node["relations"]:
                raise ValueError("automatic_calendar: explicit auto-date dependency")
            continue
        if not kept.intersection((a, b)):
            continue
        label = f"{link['fromTable']} -> {link['toTable']}"
        if (not pbi._many_to_one(link) or link.get("type", "singleColumn") != "singleColumn"
                or link.get("crossFilteringBehavior", "oneDirection") not in ("oneDirection", "bothDirections")
                or link.get("securityFilteringBehavior", "oneDirection") != "oneDirection"
                or link.get("relyOnReferentialIntegrity", False)):
            raise ValueError("complex_relationship: " + label)
        if _endpoints(link) in included:
            continue
        if not link.get("isActive", True) and i not in node["relations"]:
            continue
        if (i in node["relations"] or a in kept and b in kept
                or link.get("crossFilteringBehavior") == "bothDirections"):
            raise ValueError("omitted_relationship: " + label)
        if a in kept and link.get("isActive", True):
            omitted.add(tables[b]["name"])
    return sorted(omitted)


def _projection(node, index, doc, tables, fields, links, generic):
    closure = [index[name] for name in node["dependencies"]]
    homes = {m["table"] for m in closure + [node]}
    required = set(node["tables"]) | homes
    for name in sorted(required):
        if name.casefold() not in tables:
            raise ValueError("automatic_calendar: " + name)
        if pbi._calculated(tables[name.casefold()]):
            raise ValueError("calculated_table: " + name)
    # Keep the established common axes when they cover every referenced table.
    # Otherwise a target on a different fact can select its own two dimensions.
    named = {t["name"]: t for t in tables.values()}
    if generic and required <= generic["schema"].keys():
        axes = {a[0] for a in generic["axes"].values()}
        facts = required - axes
        if not facts:
            facts.add(next(iter(generic["keys"])))
        relevant = [r for r in links if r["fromTable"] in facts and r["toTable"] in axes]
    else:
        relevant = [r for r in links if r["fromTable"] in required]
        refs = required & {r["toTable"] for r in relevant}
        if refs:
            # A referenced entity dimension takes precedence over unrelated
            # slicers. For a date-only reference, keep candidate entity axes.
            def dated(r):
                t, c = pbi._target(r)
                return pbi._calendar_key(named[t], fields[t][c])
            kinds = {dated(r) for r in relevant if r["toTable"] in refs}
            relevant = [r for r in relevant if dated(r) not in kinds or r["toTable"] in refs]
    projected = pbi._project(named, fields, relevant, closure + [node])
    spec = projected["schema"]
    if absent := required - spec["schema"].keys():
        raise ValueError("outside_star: " + ", ".join(sorted(absent)))
    if node["table"] not in spec["keys"]:
        raise ValueError("unsupported_target_home: " + node["table"])
    spec["measure_table"] = node["table"]
    # Inactive date roles enter the projection only if the closure mentions
    # their join fields. The active links establish the external axes.
    cols = {tuple(c) for c in node["columns"]}
    spec["relationships"] = [r for r in spec["relationships"]
                             if r["active"] or (r["fromTable"], r["fromColumn"]) in cols]
    omitted = _check_paths(doc, tables, spec, node)
    warnings = []
    if omitted:
        warnings.append("No external filters on omitted lookup tables: " + ", ".join(omitted) + ".")
    for t in spec["schema"]:
        if pbi._calculated(named[t]):
            raise ValueError("calculated_table: " + t)
        if any(p.get("mode") in ("directQuery", "dual", "directLake") for p in named[t].get("partitions", [])):
            raise ValueError("external_storage_mode: " + t)
    for t, c in sorted(cols):
        if c not in spec["schema"][t]:
            raise ValueError(f"omitted_column: {t}[{c}]")
        kind = pbi._kind(fields[t][c])
        if kind == "int64" and spec["schema"][t][c] == "string":
            raise ValueError(f"numeric_entity_key: {t}[{c}]")
    entity = spec["axes"]["entity"]
    if pbi._kind(fields[entity[0]][entity[1]]) == "int64":
        warnings.append("Synthetic labels replace integer entity keys used only for joins.")
    keep = cols | set(spec["keys"].items()) | {tuple(a) for a in spec["axes"].values()}
    for link in spec["relationships"]:
        for side in ("from", "to"):
            keep.add((link[side + "Table"], link[side + "Column"]))
    for table, columns in spec["schema"].items():
        for col in list(columns):
            if (table, col) not in keep:
                del columns[col]
            elif col in fields[table] and pbi._kind(fields[table][col]) in ("decimal", "currency"):
                columns[col] = "decimal"
    if closure:
        spec["measures"] = [{k: m[k] for k in ("table", "name", "expression")} for m in closure]
    contract(spec)
    if len(json.dumps(spec, ensure_ascii=False, separators=(",", ":")).encode()) >= 32768:
        raise ValueError("schema_limit: dependency closure exceeds 32 KiB")
    return spec, warnings


def import_model(data, filename):
    """Read a local model, retaining a per-target disposition for failed projections."""
    doc, tables = pbi._read(data, filename, catalog_only=True)
    nodes = measure_graph.analyze(doc)
    index = {m["name"]: m for m in nodes}
    columns = {key: pbi._index(pbi._items(t, "columns")) for key, t in tables.items()}
    fields = {tables[k]["name"]: {c["name"]: c for c in cols.values()} for k, cols in columns.items()}
    spec, links, warnings = None, [], []
    try:
        links = list(pbi._links(doc, tables, columns))
        draft = pbi._project({t["name"]: t for t in tables.values()}, fields, links, nodes)
        spec, warnings = draft["schema"], draft["warnings"]
    except ValueError as exc:
        warnings.append("Generic star unavailable. " + str(exc))
    secure = any(r.get("tablePermissions") for r in pbi._items(doc, "roles"))
    for m in nodes:
        m.update(schema=None, warnings=[], definition=format_measure(m["name"], m["expression"])
                 if m["expression"] else "")
        if secure:
            m["issues"].append("role_filters: source security filters cannot be reproduced")
        if m["name"].casefold() == "candidate":
            m["issues"].append("reserved_name: Candidate")
        if len(m["expression"].encode("utf-16-le")) > 131072:
            m["issues"].append("expression_limit: target exceeds 65536 UTF-16 units")
        if not m["issues"]:
            try:
                m["schema"], m["warnings"] = _projection(m, index, doc, tables, fields, links, spec)
            except ValueError as exc:
                message = str(exc)
                m["issues"].append(message if ": " in message else "unsupported_star: " + message)
    return dict(schema=spec, measures=nodes, warnings=warnings, fidelity=counts(nodes))
