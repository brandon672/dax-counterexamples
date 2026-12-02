"""Conservative diagnostics for a single DAX measure and its public physical schema."""
import re


LEXEMES = re.compile(
    r'(?P<space>\s+)|(?P<comment>//[^\r\n]*|--[^\r\n]*|/\*[\s\S]*?(?:\*/|$))'
    r'|(?P<string>"(?:[^"]|"")*(?:"|$))'
    r"|(?P<table>'(?:[^']|'')*(?:'|$))"
    r'|(?P<column>\[(?:[^\]]|\]\])*(?:\]|$))'
    r'|(?P<word>[^\W\d]\w*)|(?P<symbol>.)'
)
# These can precede an unqualified [Measure] or [Column] in DAX expressions.
KEYWORDS = {"var", "return", "not", "in", "as", "by", "order", "asc", "desc",
            "start", "at", "evaluate", "define", "measure", "column", "table"}


def _name(token):
    kind, text = token
    if kind == "table":
        return text[1:-1].replace("''", "'")
    if kind == "column":
        return text[1:-1].replace("]]", "]")
    return text


def _ref(table, column):
    return "'" + table.replace("'", "''") + "'[" + column.replace("]", "]]") + "]"


def analyze(expression, schema):
    """Return ordered {code, token, message} diagnostics using only the supplied inputs.

    Missing-name checks apply to qualified references. Bare measures, variable-based
    references and names explicitly introduced as virtual columns are left unresolved.
    An empty list means these checks found no evidence.
    """
    tokens = [(m.lastgroup, m.group()) for m in LEXEMES.finditer(expression)
              if m.lastgroup not in {"space", "comment"}]
    tables = {table.casefold(): table for table in schema}
    columns = {table: {c.casefold(): c for c in fields} for table, fields in schema.items()}
    variables = set()
    virtual = set()
    for i, (kind, text) in enumerate(tokens):
        if kind == "word" and text.casefold() in {"var", "as", "table"} and i + 1 < len(tokens):
            variables.add(_name(tokens[i + 1]).casefold())
        if kind == "string":
            # DAX constructors can introduce a qualified virtual column by its
            # text name, e.g. ADDCOLUMNS(T, "Aux[Value]", ...).
            value = text[1:-1].replace('""', '"')
            parsed = re.fullmatch(r"('(?:[^']|'')+'|[\w ]+)\[([^\]]+)\]", value)
            if parsed:
                owner, col = parsed.groups()
                owner = owner.strip("'").replace("''", "'")
                virtual.add((owner.casefold(), col.casefold()))

    findings = []
    seen = set()

    def add(code, token, message):
        key = (code, token.casefold())
        if key not in seen:
            seen.add(key)
            findings.append({"code": code, "token": token, "message": message})

    def word_at(i, word):
        return (i < len(tokens) and tokens[i][0] == "word"
                and tokens[i][1].casefold() == word)

    def symbol_at(i, value):
        return i < len(tokens) and tokens[i] == ("symbol", value)

    # Match only calls whose opening parenthesis can be paired with a closing one.
    stack = []
    closing = {}
    for i, token in enumerate(tokens):
        if token == ("symbol", "("):
            stack.append(i)
        elif token == ("symbol", ")") and stack:
            closing[stack.pop()] = i

    for i, (kind, text) in enumerate(tokens):
        if word_at(i, "group") and word_at(i + 1, "by"):
            add("SQL_GROUP_BY", "GROUP BY", "候选公式写有 SQL 的 GROUP BY 子句。请改用 DAX 可接受的表表达式。")
        if word_at(i, "distinctcount") and symbol_at(i + 1, "("):
            if word_at(i + 2, "filter") and symbol_at(i + 3, "("):
                add("DISTINCTCOUNT_TABLE_ARGUMENT", "DISTINCTCOUNT(FILTER(",
                    "DISTINCTCOUNT 要求参数是一列；FILTER 返回整张表。请分别处理筛选条件与需要去重的列。")
            end = closing.get(i + 1)
            if end is not None and word_at(end + 1, "filter") and not symbol_at(end + 2, "("):
                add("DANGLING_FILTER", "DISTINCTCOUNT(...) FILTER",
                    "DISTINCTCOUNT 调用结束后直接接了 FILTER，且 FILTER 后没有函数括号。请检查筛选条件如何进入计算。")

        if kind not in {"word", "table"} or i + 1 >= len(tokens) or tokens[i + 1][0] != "column":
            continue
        # An unfinished bracketed identifier has no definite column name.
        if not re.fullmatch(r"\[(?:[^\]]|\]\])*\]", tokens[i + 1][1]):
            continue
        table = _name(tokens[i])
        column = _name(tokens[i + 1])
        owner, field = table.casefold(), column.casefold()
        if owner in variables or (kind == "word" and owner in KEYWORDS) or (owner, field) in virtual:
            continue
        physical = tables.get(owner)
        if physical is not None and field in columns[physical]:
            continue
        reference = text + tokens[i + 1][1]
        if physical is None:
            code = "UNKNOWN_TABLE"
            message = f"题面没有名为 {table} 的表，引用 {reference} 无法在给定表结构中找到。"
        else:
            code = "UNKNOWN_COLUMN"
            message = f"题面中的表 {physical} 没有列 {column}，请核对引用 {reference}。"
        owners = [t for t, fields in columns.items() if field in fields]
        if len(owners) == 1:
            t = owners[0]
            message += f"题面中同名列仅见于 {_ref(t, columns[t][field])}，请核对是否意在引用它。"
        add(code, reference, message)
    return findings
