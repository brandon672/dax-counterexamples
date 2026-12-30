"""Resolve measure references against a local Tabular model.

The DAX scanner retains the original expression. Even an apparently simple
reference inside SUMX can introduce context transition at the call site.
"""
from collections import defaultdict

from context_risk import _Call, _LEXER, _parse, _token, _unwrap


# Bare constants occur in date, sorting, type and relationship arguments.
_CONSTANTS = set("""
    TRUE FALSE ASC DESC BOTH NONE ONEWAY ONEWAY_LEFTFILTERSRIGHT ONEWAY_RIGHTFILTERSLEFT
    DAY WEEK MONTH QUARTER YEAR HOUR MINUTE SECOND DENSE SKIP INTEGER DOUBLE STRING
    BOOLEAN DATETIME CURRENCY DECIMAL VARIANT KEEP TIES DEFAULT LAST FIRST
""".split())
_GRAMMAR = {"VAR", "RETURN", "IN", "NOT"}
_DYNAMIC = {
    "SELECTEDMEASURE", "SELECTEDMEASURENAME", "SELECTEDMEASUREFORMATSTRING", "ISSELECTEDMEASURE",
    "EXTERNALMEASURE", "USERPRINCIPALNAME", "USERNAME", "USEROBJECTID", "USERCULTURE", "CUSTOMDATA",
    "NAMEOF", "EARLIER", "EARLIEST", "EVALUATEANDLOG",
}
# An extension column introduced by a string may shadow a physical column
# or measure. Resolving it would require a table expression's output schema.
_VIRTUAL = {"ADDCOLUMNS", "SELECTCOLUMNS", "ROW", "GROUPBY", "SUMMARIZE", "SUMMARIZECOLUMNS",
            "DATATABLE", "GENERATESERIES", "CURRENTGROUP"}

# The import path can receive a compressed, untrusted model. Traversing the
# closure for every caller can cost far more than scanning the source once.
_MAX_NODES = 4096
_MAX_CLOSURE_WORK = 262144


def _scan(text):
    if not text or "\0" in text:
        raise ValueError("empty or invalid expression")
    if len(text) > 65536:
        raise ValueError("expression length limit exceeded")
    for i, match in enumerate(_LEXER.finditer(text)):
        token, kind = match.group(), match.lastgroup
        if i >= 16384:
            raise ValueError("token limit exceeded")
        if kind in {"column", "string", "table"}:
            end = "]" if kind == "column" else token[0]
            if len(token) < 2 or not token.endswith(end) or token[1:-1].count(end) % 2:
                raise ValueError("unterminated string or identifier")
        if kind == "comment" and token.startswith("/*") and (len(token) < 4 or not token.endswith("*/")):
            raise ValueError("unterminated comment")
    tree = _parse(text)
    if not tree:
        raise ValueError("empty expression or unbalanced delimiters")
    return tree


def _endpoint(link, side):
    return tuple(str(link.get(side + suffix, "")).upper() for suffix in ("Table", "Column"))


class _Catalog:
    def __init__(self, doc):
        from pbi_import import _calculated, _index, _items, _name

        tables = _items(doc, "tables")
        _index(tables)
        self.tables = {}
        self.columns = defaultdict(list)
        self.measures = defaultdict(list)
        self.nodes = []
        self.calculated, self.groups = set(), []
        self.links = defaultdict(list)
        self.functions = {_name(f).upper() for f in _items(doc, "functions")}
        for table in tables:
            home = _name(table)
            self.tables[home.upper()] = home
            if _calculated(table):
                self.calculated.add(home)
            if "calculationGroup" in table:
                self.groups.append(home)
            columns = _items(table, "columns")
            _index(columns)
            for column in columns:
                for owner in (None, home):
                    self.columns[owner, _name(column).upper()].append((home, column))
            for m in _items(table, "measures"):
                name = _name(m)
                expr = m.get("expression")
                if isinstance(expr, list) and all(isinstance(line, str) for line in expr):
                    expr = "\n".join(expr)
                if len(self.nodes) >= _MAX_NODES:
                    raise ValueError("Unsupported measure graph size. Export at most 4096 measures.")
                for owner in (None, home):
                    self.measures[owner, name.upper()].append(len(self.nodes))
                self.nodes.append(dict(name=name, table=home, expression=expr.strip() if isinstance(expr, str) else ""))
        for i, link in enumerate(_items(doc, "relationships")):
            pair = frozenset(_endpoint(link, side) for side in ("from", "to"))
            self.links[pair].append(i)


class _References:
    def __init__(self, catalog, node):
        self.catalog = catalog
        self.home = node["table"]
        self.unqualified = set()
        self.edges, self.tables, self.columns, self.relations, self.issues = set(), set(), set(), set(), set()
        for group in catalog.groups:
            self.issues.add(f"calculation_group: {group}")
        if len(catalog.measures[None, node["name"].upper()]) > 1:
            self.issues.add("ambiguous_measure: " + node["name"])
        try:
            self.walk(_scan(node["expression"]))
            node["parsed"] = True
        except ValueError as exc:
            node["parsed"] = False
            self.issues.add(f"parse_error: {exc}")

    def table(self, name):
        canonical = self.catalog.tables.get(name.upper())
        if not canonical:
            self.issues.add(f"missing_table: {name}")
            return
        self.tables.add(canonical)
        if canonical in self.catalog.calculated:
            self.issues.add(f"calculated_table: {canonical}")

    def reference(self, owner, field, *, direct_sum=False):
        key = field.upper()
        prefix = self.catalog.tables.get(owner.upper()) if owner else None
        if owner and not prefix:
            self.issues.add(f"missing_table: {owner}")
            return
        columns = self.catalog.columns.get((prefix, key), ())
        measures = self.catalog.measures.get((prefix, key), ())
        # Native SUM([Amount]) binds the home column, even with a second
        # Amount elsewhere. SUMX(Credits, [Amount]) can bind Credits instead.
        # Restrict this exception to the exact scalar shape tested in Tabular.
        if direct_sum and not measures and columns:
            local = self.catalog.columns.get((self.home, key), ())
            if local or len(columns) == 1:
                columns = local
        label = f"{prefix or ''}[{field}]"
        if len(columns) + len(measures) > 1:
            self.issues.add(f"ambiguous_reference: {label}")
        elif measures:
            self.edges.add(measures[0])
        elif columns:
            table, col = columns[0]
            self.table(table)
            self.columns.add((table, col["name"]))
            if owner is None:
                self.unqualified.add((table, col["name"]))
            if "expression" in col or col.get("type") in ("calculated", "calculatedTableColumn"):
                self.issues.add(f"calculated_column: {table}[{col['name']}]")
        else:
            self.issues.add(f"missing_reference: {label}")

    def explicit_link(self, call):
        endpoints = []
        for arg in call.args[:2]:
            seq = _unwrap(arg)
            if len(seq) == 2 and _token(seq[0], "table", "word") and _token(seq[1], "column"):
                endpoints.append(tuple(x[1].upper() for x in seq))
        if len(endpoints) != 2 or len(call.args) != (2 if call.name == "USERELATIONSHIP" else 3):
            self.issues.add(f"unsupported_relationship: {call.name}")
            return
        links = self.catalog.links.get(frozenset(endpoints), ())
        if len(links) == 1:
            self.relations.add(links[0])
        else:
            code = "ambiguous" if links else "missing"
            self.issues.add(f"{code}_relationship: {call.name} " +
                            ", ".join(f"{t}[{c}]" for t, c in endpoints))

    def walk(self, tree):
        local_arg = None
        if (len(tree) == 1 and isinstance(tree[0], _Call) and tree[0].name == "SUM"
                and len(tree[0].args) == 1 and len(tree[0].args[0]) == 1):
            local_arg = tree[0].args[0]
        pending = [(tree, frozenset())]
        while pending:
            expr, variables = pending.pop()
            i = 0
            while i < len(expr):
                item = expr[i]
                i += 1
                if isinstance(item, _Call):
                    fn = item.name
                    if fn in _VIRTUAL or fn in _DYNAMIC or fn in self.catalog.functions:
                        self.issues.add(f"unsupported_function: {fn}")
                    if fn in {"USERELATIONSHIP", "CROSSFILTER"}:
                        self.explicit_link(item)
                    pending.extend((arg, variables) for arg in item.args)
                    continue
                kind, name = item
                if kind == "column":
                    self.reference(None, name, direct_sum=expr is local_arg)
                elif kind == "word" and name == "VAR":
                    if i + 2 >= len(expr) or not _token(expr[i], "word") or expr[i+1] != ("symbol", "="):
                        raise ValueError("invalid VAR declaration")
                    if len(variables) >= 256:
                        raise ValueError("VAR limit exceeded")
                    variables = variables | {expr[i][1]}
                    i += 2
                elif kind == "word" and (name in _GRAMMAR or
                                          name == "DT" and i < len(expr) and _token(expr[i], "string")):
                    continue
                elif kind in {"word", "table"}:
                    if i < len(expr) and _token(expr[i], "column"):
                        if kind == "word" and name in variables:
                            self.issues.add(f"unsupported_variable_column: {name}")
                        else:
                            self.reference(name, expr[i][1])
                        i += 1
                    elif kind == "word" and name in variables:
                        continue
                    elif kind == "table" or name in self.catalog.tables:
                        self.table(name)
                    elif name not in _CONSTANTS:
                        self.issues.add(f"unknown_identifier: {name}")
                elif kind == "symbol" and name == ".":
                    self.issues.add("unsupported_path: dotted identifier")


def analyze(doc):
    """Return one record per source measure, retaining order and original spelling.

    Direct edges point to model measures. The closure lists dependencies before
    their callers. Physical column, table and explicit relationship references
    include those reached through the closure. A parsed measure can still have
    unresolved names or depend on unsupported features.
    """
    catalog = _Catalog(doc)
    nodes = catalog.nodes
    refs = [_References(catalog, node) for node in nodes]
    remaining = _MAX_CLOSURE_WORK
    for root, node in enumerate(nodes):
        # Track the current path separately from finished nodes. Two callers
        # sharing a dependency are a diamond, not a cycle.
        path, done = {}, set()
        tables, columns, unqualified, links, issues = set(), set(), set(), set(), set()
        order, stack = [], [(root, False)]
        cyclic = False
        while stack:
            idx, closing = stack.pop()
            if closing:
                path.pop(idx)
                done.add(idx)
                if idx != root:
                    order.append(nodes[idx]["name"])
            elif idx in path:
                if not cyclic:
                    loop = list(path)[path[idx]:] + [idx]
                    issues.add("cycle: " + " -> ".join(nodes[n]["name"] for n in loop))
                    cyclic = True
            elif idx not in done:
                path[idx] = len(path)
                r = refs[idx]
                remaining -= 1 + len(r.edges) + len(r.tables) + len(r.columns) + len(r.relations) + len(r.issues)
                if remaining < 0:
                    raise ValueError("Unsupported measure graph density. Export a smaller dependency graph.")
                tables.update(r.tables)
                columns.update(r.columns)
                unqualified.update(r.unqualified)
                links.update(r.relations)
                issues.update(r.issues)
                stack.append((idx, True))
                stack.extend((n, False) for n in sorted(r.edges, reverse=True))
        node.update(direct=[nodes[n]["name"] for n in sorted(refs[root].edges)],
                    dependencies=order, tables=sorted(tables), columns=[list(c) for c in sorted(columns)],
                    unqualified_columns=[list(c) for c in sorted(unqualified)],
                    relations=sorted(links), issues=sorted(issues))
    return nodes
