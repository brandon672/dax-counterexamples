"""Build the research-branch report and its byte-identical static copy."""
import argparse
from io import BytesIO
from pathlib import Path

from render_context import (Canvas, A4, W, H, LEFT, WIDTH, INK, GREEN, SUB, RULE, PALE,
                            fonts, TTFont, Paragraph, ParagraphStyle, inline, color, draw_table)
from semantic_audit import AUTHOR, PAPER, SITE, check_text, verify

TOPICS = ["Motivation", "Study design", "Scalar and relational checks", "Budget and input effects",
          "Query shape", "Deletion certificates", "External validity", "Discussion", "Replication"]


def heading(canvas, n):
    canvas.setFillColor(color(GREEN))
    canvas.rect(LEFT, H-42, 24, 3, stroke=0, fill=1)
    canvas.setStrokeColor(color(RULE))
    canvas.line(LEFT+24, H-41, W-LEFT, H-41)
    canvas.line(LEFT, 45, W-LEFT, 45)
    canvas.setFont("SansBold", 9)
    canvas.drawString(LEFT, H-33, "DAX COUNTEREXAMPLE LAB     /     RESEARCH NOTES")
    canvas.setFillColor(color(SUB))
    canvas.setFont("Sans", 9)
    canvas.drawRightString(W-LEFT, H-33, TOPICS[n-1])
    canvas.drawString(LEFT, 28, "Hongyu Wang     /     When a DAX Total Looks Plausible")
    canvas.drawRightString(W-LEFT, 28, f"{n:02}    /    {len(TOPICS):02}")


def listing(canvas, block, y):
    lines = block.splitlines()[1:-1]
    size = 9.55
    height = len(lines)*14 + 16
    canvas.setFillColor(color(PALE))
    canvas.rect(LEFT, y-height, WIDTH, height, stroke=0, fill=1)
    canvas.setFillColor(color(GREEN))
    canvas.rect(LEFT, y-height, 2.5, height, stroke=0, fill=1)
    canvas.setFont("Mono", size)
    for i, line in enumerate(lines):
        if fonts.stringWidth(line, "Mono", size) > WIDTH-27:
            raise ValueError("Listing exceeds margins")
        canvas.drawString(LEFT+13, y-18-14*i, line)
    return y-height-10


def page(canvas, blocks, n, leading):
    heading(canvas, n)
    y = H - 58
    for j, block in enumerate(blocks):
        if block.startswith("| "):
            y = draw_table(canvas, block.splitlines(), y)
            continue
        if block.startswith("~~~"):
            y = listing(canvas, block, y)
            continue
        face, size, lead, shade, gap = "Serif", 10.9, leading, INK, 8.5
        if block.startswith("#"):
            level = len(block.split()[0])
            face, size, lead, shade = [("SansBold", 23, 28, INK), ("SansBold", 17, 21, GREEN),
                                      ("SansBold", 12, 15, GREEN)][level-1]
            y -= 3 if j else 0
            block = block.lstrip("# ")
        elif n == 1 and j in (1, 2):
            face, size, lead, shade = "Sans", 10.1, 13.6, SUB
        elif block.startswith("Scalar checks flagged"):
            face, size, shade = "SansBold", 10.9, GREEN
        elif block.startswith("**"):
            face, size, lead, shade = "Sans", 9.5, 12.8, SUB
        elif block.startswith("["):
            size, lead, gap = 9.85, 13.4, 6.3
        style = ParagraphStyle("text", fontName=face, fontSize=size, leading=lead,
                               splitLongWords=False, textColor=color(shade))
        body = Paragraph(inline(block), style)
        _, height = body.wrap(WIDTH, H)
        if body.minWidth() > WIDTH:
            raise ValueError("Unbreakable word")
        y -= height
        body.drawOn(canvas, LEFT, y)
        y -= gap
    return y


def build(fonts_dir):
    for face, fname in (("Serif", "georgia"), ("Sans", "segoeui"), ("SansBold", "segoeuib"), ("Mono", "consola")):
        fonts.registerFont(TTFont(face, str(fonts_dir / f"{fname}.ttf")))
    text = PAPER.with_suffix(".md").read_text("utf-8")
    stream = BytesIO()
    canvas = Canvas(stream, pagesize=A4, invariant=True)
    canvas.setTitle(text.splitlines()[0][2:])
    canvas.setAuthor(AUTHOR)
    bottoms = []
    for n, blocks in enumerate(check_text(text), 1):
        canvas.bookmarkPage(str(n))
        canvas.addOutlineEntry(TOPICS[n-1], str(n))
        y = page(canvas, blocks, n, [15.6, 15.5, 15.4, 14.9, 15.3, 15.3, 14.3, 15.5, 15.6][n-1])
        bottoms.append(y)
        print(n, TOPICS[n-1], f"{y:.1f} pt")
        canvas.showPage()
    canvas.save()
    if min(bottoms) < 65:
        raise ValueError("Insufficient clearance above footer")
    data = stream.getvalue()
    verify(text, data, data)
    for file in (PAPER.with_suffix(".pdf"), SITE):
        file.write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fonts", type=Path, default=Path("C:/Windows/Fonts"))
    build(parser.parse_args().fonts)
