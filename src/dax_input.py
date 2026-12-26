"""Read a single Power BI formula-bar entry or Tabular Editor measure."""

from feedback_rules import LEXEMES, _name


def _measure_name(head):
    first = head[0].group().casefold()
    if first in {"var", "return", "evaluate", "not", "true", "false"}:
        return None
    if head[-1].lastgroup == "column":
        if first == "define" and len(head) > 2 and head[1].group().casefold() == "measure":
            head = head[2:]
        elif first == "measure":
            head = head[1:]
        if len(head) == 1 or (len(head) == 2 and head[0].lastgroup in {"word", "table"}):
            return _name(("column", head[-1].group()))
        return None

    # Keep "Measure Name" intact. MEASURE is a keyword only before a bracketed name.
    if head[0].lastgroup != "word" or first == "define":
        return None
    pieces = []
    for index, token in enumerate(head):
        if token.lastgroup not in {"word", "symbol"}:
            return None
        if index and head[index - 1].end() < token.start():
            pieces.append(" ")
        pieces.append(token.group())
    return "".join(pieces)


def parse_measure(text: str) -> tuple[str | None, str]:
    """Extract a leading definition once, otherwise preserve the expression verbatim.

    A top-level [Name] = value is a definition. Use ([Name] = value) to
    express a comparison in this ambiguous case. Strict equality stays intact.
    """
    head = []
    tokens = (m for m in LEXEMES.finditer(text.removeprefix("\ufeff"))
              if m.lastgroup not in {"space", "comment"})
    for token in tokens:
        if token.group() == "=":
            if not head or token.string.startswith("==", token.start()):
                break
            name = _measure_name(head)
            if not name:
                break
            if next(tokens, None) is None:
                raise ValueError("Enter a DAX expression after the measure name.")
            return name, token.string[token.end():].strip()
        if token.lastgroup == "symbol" and not token.group().isdigit() and token.group() != "%":
            break
        head.append(token)
    return None, text


def format_measure(name: str, expression: str) -> str:
    """Keep a formula-bar name where possible, bracketing names like Gross profit ($)."""
    body = expression.strip()
    plain = f"{name} = {body}"
    if parse_measure(plain) == (name, body):
        return plain
    return "[" + name.replace("]", "]]") + "] = " + body
