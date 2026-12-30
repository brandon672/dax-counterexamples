"""Project a Power BI template or a Tabular model onto a synthetic two-axis star."""
from collections import defaultdict
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED
from zlib import error as DeflateError

from context_axioms import IDLE
from probe_schema import _names, contract


MAX_MODEL_BYTES = 16 * 1024 * 1024
_TYPES = {"string": "string", "int64": "int64", "datetime": "dateTime", "double": "double",
          "decimal": "double", "currency": "double"}
_AUTO_DATE = ("localdatetable_", "datetabletemplate_")


def _schema_bytes(data, filename):
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_MODEL_BYTES:
        raise ValueError("Supply a nonempty model up to 16 MiB.")
    suffix = Path(filename).suffix.lower()
    if suffix == ".bim":
        return data, "utf-8-sig"
    if suffix != ".pbit":
        raise ValueError("Use a .pbit template or .bim model. Export a template first for .pbix files.")

    # A template can also contain connection settings, M queries and visuals.
    # Read only the root schema entry, never unpack the archive to disk.
    try:
        with ZipFile(BytesIO(data)) as archive:
            members = [e for e in archive.infolist() if e.filename.casefold() == "datamodelschema"]
            if len(members) != 1:
                raise ValueError("A .pbit needs exactly one DataModelSchema at the archive root.")
            entry = members[0]
            if entry.flag_bits & 1 or entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED):
                raise ValueError("Use an unencrypted, stored or deflated DataModelSchema.")
            if not 0 < entry.file_size <= MAX_MODEL_BYTES:
                raise ValueError("DataModelSchema must be nonempty and at most 16 MiB uncompressed.")
            with archive.open(entry) as stream:
                raw = stream.read(MAX_MODEL_BYTES + 1)
            if len(raw) != entry.file_size:
                raise ValueError("Incomplete DataModelSchema in .pbit.")
    except (BadZipFile, DeflateError, RuntimeError, EOFError, OSError, UnicodeError) as exc:
        raise ValueError("Cannot read DataModelSchema from the .pbit archive.") from exc
    # Power BI writes UTF-16LE, often without a BOM. Some export tools use UTF-8.
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw, "utf-16"
    return raw, "utf-16-le" if raw[1:2] == b"\0" else "utf-8-sig"


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate JSON property.")
    return result


def _nonfinite(value):
    raise ValueError("Nonfinite JSON value.")


def _items(row, key):
    items = row.get(key, [])
    if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
        raise ValueError(f"Expected a list of model objects in {key}.")
    return items


def _name(row, key="name"):
    value = row.get(key)
    if not isinstance(value, str) or not value.strip() or not value.isprintable() or len(value) > 512:
        raise ValueError(f"Invalid or missing model identifier ({key}).")
    return value


def _index(rows):
    result = {}
    for row in rows:
        key = _name(row).casefold()
        if key in result:
            raise ValueError("Table and column names must be distinct ignoring case.")
        result[key] = row
    return result


def _read(data, filename, *, catalog_only=False):
    raw, encoding = _schema_bytes(data, filename)
    try:
        doc = json.loads(raw.decode(encoding), object_pairs_hook=_unique, parse_constant=_nonfinite)
    except (ValueError, RecursionError) as exc:
        raise ValueError("Expected UTF-8 model.bim or UTF-16LE DataModelSchema with unique JSON fields.") from exc
    for key in ("createOrReplace", "create", "database", "model"):
        if isinstance(doc, dict) and key in doc:
            doc = doc[key]
    if not isinstance(doc, dict) or not _items(doc, "tables"):
        raise ValueError("No model tables found. Export the database definition with its tables.")
    tables = _index(r for r in doc["tables"] if not _name(r).casefold().startswith(_AUTO_DATE))
    if catalog_only:
        return doc, tables
    measures = []
    for table in tables.values():
        # A dedicated measures table can be calculated and have no relationships.
        # Its DAX is still useful even when the table drops out of the projection.
        for measure in _items(table, "measures"):
            expr = measure.get("expression")
            if isinstance(expr, list) and all(isinstance(line, str) for line in expr):
                expr = "\n".join(expr)
            if not isinstance(expr, str) or "\0" in expr:
                raise ValueError("Expected a DAX string or an array of DAX lines in each measure.")
            if expr.strip():
                try:
                    expr.encode("utf-8")
                except UnicodeEncodeError as exc:
                    raise ValueError("Invalid Unicode in a measure expression.") from exc
                measures.append(dict(name=_name(measure), table=table["name"], expression=expr.strip()))
    return doc, tables, measures


def list_measures(data: bytes, filename: str) -> list[dict]:
    """Read DAX even if the relationship graph cannot be represented in a probe."""
    return _read(data, filename)[2]


def _calculated(table):
    for partition in _items(table, "partitions"):
        source = partition.get("source")
        if isinstance(source, dict) and source.get("type") == "calculated":
            return True
    return table.get("type") == "calculated" or "calculationGroup" in table


def _kind(column):
    kind = column.get("dataType", column.get("inferredDataType"))
    return kind.lower() if isinstance(kind, str) else ""


def _many_to_one(rel):
    return (rel.get("fromCardinality", "many"), rel.get("toCardinality", "one")) == ("many", "one")


def _label(name):
    return re.sub(r"[\s_-]", "", name.casefold())


def _calendar_key(table, field):
    if _kind(field) == "datetime":
        return True
    return _kind(field) == "int64" and (
        table.get("dataCategory") == "Time"
        or _label(table["name"]).removeprefix("dim") in {"date", "dates", "calendar"}
        or _label(field["name"]) in {"datekey", "daykey", "dateid", "dayid"})


def _links(doc, tables, columns):
    calculated = {t for t in tables if _calculated(tables[t])}
    for rel in _items(doc, "relationships"):
        f, t = (_name(rel, end + "Table").casefold() for end in ("from", "to"))
        if f.startswith(_AUTO_DATE) or t.startswith(_AUTO_DATE):
            continue
        if f not in tables or t not in tables:
            raise ValueError("A relationship points to a table missing from the model.")
        if f in calculated:
            continue
        a, b = (_name(rel, end + "Column").casefold() for end in ("from", "to"))
        if a not in columns[f] or b not in columns[t]:
            raise ValueError("A relationship points to a missing model column.")
        # A user calendar built with CALENDAR can still supply a date key.
        # Other calculated tables require expressions that the draft omits.
        if t in calculated and not _calendar_key(tables[t], columns[t][b]):
            continue
        active = rel.get("isActive", True)
        if type(active) is not bool:
            raise ValueError("Use true or false for isActive.")
        # A separate 1:1 extension or many-to-many bridge need not invalidate
        # a usable star elsewhere in the model. Surface omissions in the draft.
        if not _many_to_one(rel):
            continue
        yield dict(fromTable=tables[f]["name"], fromColumn=columns[f][a]["name"],
                   toTable=tables[t]["name"], toColumn=columns[t][b]["name"], active=active,
                   crossFilteringBehavior=rel.get("crossFilteringBehavior", "oneDirection"))


def _target(link):
    return link["toTable"], link["toColumn"]


def _axes(links, tables, columns):
    """Find two shared dimensions from active paths. Inactive roles cannot anchor the star."""
    dates, entities = defaultdict(set), defaultdict(set)
    for rel in links:
        if not rel["active"]:
            continue
        table, col = _target(rel)
        target = columns[table][col]
        if _calendar_key(tables[table], target):
            dates[table, col].add(rel["fromTable"])
        elif _kind(target) in ("string", "int64") and tables[table].get("dataCategory") != "Time":
            entities[table, col].add(rel["fromTable"])

    def rank(entity, day, facts):
        e, d = entity[0], day[0]
        # A store and a product may both be dimensions of Sales. Prefer the
        # shared operational axis, but surface ties instead of relying on file order.
        label = _label(e).removeprefix("dim").removesuffix("s")
        store = label in {"e", "entity", "store", "warehouse", "team", "branch",
                          "site", "account", "shop", "门店", "仓库", "团队", "账户"}
        customer = label in {"customer", "client", "客户"}
        return (len(facts), tables[d].get("dataCategory") == "Time", store, customer,
                columns[d][day[1]].get("isKey") is True, columns[e][entity[1]].get("isKey") is True)

    # Avoid a quadratic scan of unrelated dimensions from a broad model.
    if len(entities) * len(dates) > 4096:
        raise ValueError("Too many possible axes. Export a smaller star before importing.")
    choices = []
    for entity, members in entities.items():
        for day, candidates in dates.items():
            facts = (members & candidates) - {entity[0], day[0]}
            if facts and entity[0] != day[0]:
                choices.append((rank(entity, day, facts), entity, day, facts))
    if not choices:
        raise ValueError("Need a shared fact with active paths to an entity key and a dateTime calendar key.")
    choices.sort(key=lambda x: x[0], reverse=True)
    if len(choices) > 1 and choices[0][0] == choices[1][0]:
        raise ValueError("Ambiguous axes. Export one shared date and entity dimension or edit a starter schema.")
    _, entity, day, facts = choices[0]
    if len(facts) > 4:
        raise ValueError("Choose a model with at most four facts sharing the same two axes.")
    return entity, day, [t for t in tables if t in facts]


def _usable(column):
    try:
        _names({column: None}, 1, "columns")
    except ValueError:
        return False
    return True


def _date_axis(join, fields):
    """An integer relationship key and the calendar slicer can name different columns."""
    table, key = join
    if _kind(fields[key]) == "datetime":
        return join
    dates = [c for c, f in fields.items() if _kind(f) == "datetime"
             and f.get("type") != "calculated" and _usable(c)]
    # Fiscal period boundaries may coexist with the marked daily column.
    marked = [c for c in dates if fields[c].get("isKey") is True]
    named = [c for c in dates if _label(c) in {"date", "calendardate", "fulldate", "fulldatealternatekey", "日期"}]
    for candidates in (marked, named, dates):
        if len(candidates) == 1:
            return table, candidates[0]
    raise ValueError(f"The calendar joins on integer {table}[{key}]. "
                     "Keep one unambiguous dateTime column in that dimension or use a dateTime "
                     "column on both sides of the active calendar relationship.")


def _project(tables, columns, links, measures):
    entity, join, facts = _axes(links, tables, columns)
    day = _date_axis(join, columns[join[0]])
    selected = {entity[0], day[0], *facts}
    relationships = [r for r in links if r["fromTable"] in facts and _target(r) in (join, entity)]
    warnings = []
    if selected != set(tables) or len(relationships) != len(links):
        omitted = sorted({r["toTable"] for r in links if r["fromTable"] in facts and r["toTable"] not in selected})
        detail = f" Omitted dimensions include {', '.join(omitted[:4])}." if omitted else ""
        warnings.append(f"Only the shared star is included.{detail} Review measures that use other tables or filters.")
    if day != join:
        warnings.append(f"{day[0]}[{day[1]}] filters synthetic YYYYMMDD keys in {join[0]}[{join[1]}]. "
                        "Check measures that compare integer date keys directly.")
    if _kind(columns[entity[0]][entity[1]]) == "int64":
        warnings.append("Entity IDs and their foreign keys use synthetic text labels. Check numeric ID comparisons.")

    # On wide tables keep likely measure inputs ahead of incidental metadata.
    # Bracketed names here are a hint, not an attempt to resolve dependencies.
    mentioned = {field.casefold() for m in measures
                 for field in re.findall(r"\[([^\[\]]{1,64})\]", m["expression"])}
    schema, keys = {}, {}
    for name, fields in columns.items():
        if name not in selected:
            continue
        refs = {r["fromColumn"]: _target(r) for r in relationships if r["fromTable"] == name}
        required = set(refs) | {c for t, c in (entity, day, join) if name == t}
        kept = schema[name] = {}
        if name in facts:
            key = next((c for c, field in fields.items() if c not in refs and _usable(c) and _kind(field) == "int64"
                        and field.get("isKey") is True and field.get("type") not in ("rowNumber", "calculated")), None)
            if not key:
                key = "RowID"
                used = {c.casefold() for c in fields}
                while key.casefold() in used:
                    key = "_" + key
                kept[key] = "int64"
            keys[name] = key
            required.add(key)
        omitted, rounded = [], False
        # Keep all join keys before applying the column cap to optional fields.
        order = sorted(fields, key=lambda col: (col not in required, col.casefold() not in mentioned))
        for col in order:
            field = fields[col]
            kind = _kind(field)
            dtype = _TYPES.get(kind)
            if col in refs:
                parent, target = refs[col]
                if kind != _kind(columns[parent][target]):
                    raise ValueError(f"Check the relationship type of {name}[{col}].")
            if (len(kept) >= 24 or not dtype or field.get("type") in ("rowNumber", "calculated")
                    or not _usable(col)):
                if col in required:
                    raise ValueError(f"Cannot represent key {name}[{col}] in the probe schema.")
                if field.get("type") != "rowNumber":
                    omitted.append(col)
                continue
            if refs.get(col) == entity or (name, col) == entity:
                dtype = "string"
            kept[col] = dtype
            rounded |= kind in ("currency", "decimal")
        if omitted:
            warnings.append(f"{name} omits {len(omitted)} calculated, unsupported or excess columns. "
                            f"Review the measure for references to {', '.join(omitted[:3])}.")
        if rounded:
            warnings.append(f"{name} uses double for fixed-point amounts. Review rounding-sensitive measures.")

    if measures:
        warnings.append("This is a generic star draft. Select a target measure to reconstruct its dependencies.")
    hosts = {m["table"] for m in measures}
    host = next((name for name in facts if name in hosts), facts[0])
    spec = dict(schema=schema, axes=dict(entity=list(entity), date=list(day)), keys=keys,
                measure_table=host, relationships=relationships, axioms=[IDLE])
    contract(spec)
    if len(json.dumps(spec, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) > 32 * 1024:
        raise ValueError("Reduce the number of fields so the schema fits within 32 KiB.")
    return dict(schema=spec, measures=measures, warnings=warnings)


def import_model(data: bytes, filename: str) -> dict:
    """Build a probe contract without carrying over partitions, credentials or source data."""
    doc, tables, measures = _read(data, filename)
    columns = {key: _index(_items(table, "columns")) for key, table in tables.items()}
    links = list(_links(doc, tables, columns))
    named_tables = {t["name"]: t for t in tables.values()}
    named_fields = {tables[t]["name"]: {c["name"]: c for c in fields.values()} for t, fields in columns.items()}
    result = _project(named_tables, named_fields, links, measures)
    if any(not _many_to_one(r) for r in doc.get("relationships", [])):
        result["warnings"].append("Only many-to-one relationships were considered. Review any omitted filters.")
    return result
