"""Typeset the reviewed English companion report. Only this build needs ReportLab."""
import argparse
from html import escape
from math import log
from pathlib import Path
import re

from reportlab.lib.colors import HexColor as color
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics as fonts
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

from check_context import AUTHOR, PAPER, check_manuscript

W, H = A4
LEFT = 52
WIDTH = W - 2 * LEFT
INK, GREEN, SUB = "#192f36", "#00665d", "#46626b"
RULE, PALE = "#c6d6d7", "#eaf4f1"
TOPICS = ["Screening", "Contracts", "Method", "Search results", "Finite domains",
          "Reduction", "Repair", "Validity", "Reproduction"]
BODY = dict(fontName="Serif", textColor=color(INK), splitLongWords=False)
LINK = re.compile(r"\[([^\]]+)\]\((https://[^\s)]+)\)")


def inline(text):
    body = escape(text)
    body = LINK.sub(r'<a href="\2" color="#00665d">\1</a>', body)
    body = re.sub(r"\*\*(.+?)\*\*", r'<font name="SansBold" color="#004e49">\1</font>', body)
    return re.sub(r'\x60([^\x60]+)\x60', r'<font name="Mono">\1</font>', body)


def draw_table(c, rows, top):
    rows = [[s.strip() for s in line.strip("|").split("|")] for line in rows]
    align = [t.endswith(":") for t in rows.pop(1)]
    head = rows[0]
    scale = 8.45 if len(head) > 9 else 9.35
    widths = [max(fonts.stringWidth(x, "SansBold", scale) for x in column) for column in zip(*rows, strict=True)]
    space = (WIDTH - sum(widths)) / len(head)
    if space < 5:
        raise ValueError(f"Check column widths in {head}")
    step = scale + 8.4
    for i, row in enumerate(rows):
        y = top - step * (i + 1)
        c.setFillColor(color(PALE if i == 0 else "#f5f8f8" if i % 2 == 0 else "#ffffff"))
        c.rect(LEFT, y, WIDTH, step, stroke=0, fill=1)
        c.setFillColor(color(GREEN if i == 0 else INK))
        c.setFont("SansBold" if i == 0 or row[0] == "All" else "Sans", scale)
        x = LEFT
        for label, right, width in zip(row, align, widths, strict=True):
            if right:
                c.drawRightString(x + width + space * .5, y + 5, label)
            else:
                c.drawString(x + space * .5, y + 5, label)
            x += width + space
        if i == 0 or i == len(rows)-1 or i == 4 and head[0] in ("Policy", "Drafts"):
            c.setStrokeColor(color(RULE))
            c.line(LEFT, y, W-LEFT, y)
    return y - 7


def figure(c, top, rows):
    data = [s.strip("|").split("|") for s in rows[2:]]
    budgets = [int(k) for k in rows[0].strip("|").split("|")[1:8]]
    # A common log axis separates the first few probes. The right panel
    # needs a narrower range to distinguish the policies near saturation.
    width, height = 211, 88
    ticks = [(0, 2, 4, 6, 8), (7, 8, 9, 10, 11)]
    colors = ["#6e5e91", "#256ab0", "#b44b18", GREEN]
    dashes = [[1, 2], [5, 2], [4, 2, 1, 2], []]
    c.saveState()
    for i, name in enumerate(["Random", "Rotation", "Static", "Adaptive"]):
        x = LEFT + 46 + 105*i
        c.setStrokeColor(color(colors[i]))
        c.setLineWidth(1.6)
        c.setDash(dashes[i])
        c.line(x, top-9, x+17, top-9)
        c.setFont("Sans", 9)
        c.setFillColor(color(INK))
        c.drawString(x+22, top-12, name)
    for j, title in enumerate(["L   /   Laws only", "L+R   /   Laws and reference"]):
        left = LEFT + 19 + 253*j
        bottom = top - 131
        low, high = ticks[j][0], ticks[j][-1]

        def x(budget):
            return left + width * log(budget / budgets[0]) / log(budgets[-1] / budgets[0])

        def y(count):
            if not low <= count <= high:
                raise ValueError(f"Point outside the axis range for {title}")
            return bottom + height * (count - low) / (high - low)

        c.setFillColor(color(INK))
        c.setFont("SansBold", 9.4)
        c.drawString(left, top-31, title)
        c.setFont("Sans", 8.1)
        c.setFillColor(color(SUB))
        c.setLineWidth(.35)
        c.setDash([])
        c.setStrokeColor(color(RULE))
        for count in ticks[j]:
            c.drawRightString(left-6, y(count)-2.7, str(count))
            c.line(left, y(count), left+width, y(count))
        for marker in budgets:
            c.drawCentredString(x(marker), bottom-12, str(marker))
        for i, row in enumerate(data[j*4:j*4+4]):
            points = [(x(k), y(float(v))) for k, v in zip(budgets, row[1:8], strict=True)]
            c.setStrokeColor(color(colors[i]))
            c.setFillColor(color(colors[i]))
            c.setDash(dashes[i])
            c.setLineWidth(1.35)
            line = c.beginPath()
            line.moveTo(*points[0])
            for point in points[1:]:
                line.lineTo(*point)
            c.drawPath(line)
            for point in points:
                c.circle(*point, 1.75, stroke=0, fill=1)
    c.restoreState()
    return top - 152


def page(c, number, blocks, leading, title):
    c.setLineWidth(.55)
    c.setFillColor(color(GREEN))
    c.setFont("SansBold", 8.8)
    c.drawString(LEFT, H-35, "DAX COUNTEREXAMPLE LAB")
    c.setFillColor(color(SUB))
    c.setFont("Sans", 9)
    c.drawRightString(W-LEFT, H-35, TOPICS[number-1])
    c.setStrokeColor(color(RULE))
    for y in [H-44, 44]:
        c.line(LEFT, y, W-LEFT, y)
    c.drawString(LEFT, 28, title + "    /    Research series 3.0")
    c.drawRightString(W-LEFT, 28, f"{number}   /   {len(TOPICS)}")
    top = H-60
    for j, text in enumerate(blocks):
        if text.startswith("|"):
            rows = text.splitlines()
            top = draw_table(c, rows, top)
            if text.startswith("| Policy"):
                top = figure(c, top, rows)
            continue
        face, size, lead, shade, gap = "Serif", 10.7, leading, INK, 7.6
        if text.startswith("#"):
            level = len(text.split(" ")[0])
            face, size, lead, shade = [("SansBold", 20.6, 25, INK), ("SansBold", 16.4, 20.4, GREEN),
                                      ("SansBold", 11.7, 15, GREEN)][level-1]
            text = text.lstrip("# ")
            if j:
                top -= 4
        elif number == 1 and j == 1:
            face, size, lead, shade = "Sans", 10, 12, SUB
        elif text.startswith("**Table") or text.startswith("**Figure"):
            face, size, lead, shade = "Sans", 9.6, 12.8, SUB
        elif text.startswith("> ") or text.startswith("~~~"):
            box = text.startswith("~~~")
            lines = text.splitlines()[1:-1] if box else [text[2:]]
            face, size, lead = ("Mono", 9.5, 13.5) if box else ("SansBold", 11.6, 16)
            if any(fonts.stringWidth(line, face, size) > WIDTH - 24 for line in lines):
                raise ValueError(f"Display exceeds the text width on page {number}")
            height = lead * len(lines) + 14
            c.setFillColor(color(PALE))
            c.rect(LEFT, top-height, WIDTH, height, fill=1, stroke=0)
            c.setFillColor(color(GREEN))
            c.rect(LEFT, top-height, 2, height, fill=1, stroke=0)
            c.setFont(face, size)
            for k, row in enumerate(lines):
                c.drawString(LEFT+12, top-7-size-k*lead, row)
            top -= height + 9
            continue
        elif text.startswith("["):
            face, size, lead, gap = "Serif", 9.6, 12.6, 5
        style = dict(BODY, fontName=face, fontSize=size, leading=lead, textColor=color(shade))
        content = inline(text)
        paragraph = Paragraph(content, ParagraphStyle("text", **style))
        _, height = paragraph.wrap(WIDTH, H)
        top -= height
        paragraph.drawOn(c, LEFT, top)
        top -= gap
    return top


def build(output, font_dir):
    for face, filename in (("Serif", "georgia"), ("Sans", "segoeui"), ("SansBold", "segoeuib"), ("Mono", "consola")):
        fonts.registerFont(TTFont(face, str(font_dir / f"{filename}.ttf")))
    md = PAPER.with_suffix(".md").read_text(encoding="utf8")
    check_manuscript(md)
    pages = md.replace("\x60\x60\x60", "~~~").strip().split("\n---\n")
    if len(pages) != len(TOPICS):
        raise ValueError("Check section breaks")
    c = Canvas(str(output), pagesize=A4, invariant=True)
    title = md.splitlines()[0][2:]
    c.setTitle(title)
    c.setAuthor(AUTHOR)
    for n, section in enumerate(pages, 1):
        c.bookmarkPage(str(n))
        c.addOutlineEntry(TOPICS[n-1], str(n))
        blocks = section.strip().split("\n\n")
        # Keep type sizes and table geometry stable across the nine sections.
        leading = [14.5, 14.5, 14.5, 14.4, 14.0, 14.0, 14.2, 15.0, 14.0][n-1]
        end = page(c, n, blocks, leading, title)
        print(n, TOPICS[n-1], f"bottom {end:.0f} pt")
        if end < 70:
            raise ValueError(f"Page {n} overflows the text area")
        c.showPage()
    c.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fonts", type=Path, default=Path("C:/Windows/Fonts"))
    args = parser.parse_args()
    build(args.out, args.fonts)
