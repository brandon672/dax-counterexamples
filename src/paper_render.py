"""Print the study Markdown as a searchable PDF, using an installed Chromium browser."""

import argparse
from html import escape
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import urlsplit


from lab_paths import ROOT

PAPER_DIR = ROOT / "studies" / "papers"
INLINE = re.compile(r"(`[^`\n]+`|\[[^\]\n]+\]\([^\s)]+\)|\*\*[^*]+\*\*)")
HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
LIST = re.compile(r"^(?:([-*+])|(\d+)\.)\s+(.*)$")
DIVIDER = re.compile(r"^:?-{3,}:?$")
STYLE = """
@page {size:A4; margin:19mm 22mm 20mm;
 @top-left {content:"DAX 反例实验室"; font:8pt "Microsoft YaHei","Noto Sans CJK SC",sans-serif; color:#52655f}
 @bottom-right {content:counter(page) " / " counter(pages); font:9pt Arial,sans-serif; color:#53665e}}
*{box-sizing:border-box} body{margin:0;color:#202c2b;font:10.8pt/1.65 "SimSun","Songti SC","Noto Serif CJK SC","Noto Serif SC",serif;font-variant-numeric:tabular-nums}
h1,h2,h3,h4,h5,h6,th,.subtitle{font-family:"Microsoft YaHei","Noto Sans SC","Noto Sans CJK SC","PingFang SC",sans-serif}
h1{font-size:23pt;line-height:1.32;letter-spacing:-.04em;margin:0 0 3.2mm;color:#153e38;text-wrap:balance}
h2,h3,h4,h5,h6{break-after:avoid;line-height:1.35;color:#174e42}
h2{font-size:14.6pt;border-bottom:.45pt solid #a7b8ae;padding-bottom:1.5mm;margin:5.1mm 0 2.6mm}
h3{font-size:12pt;margin:4mm 0 2mm}.subtitle{font-size:10pt;color:#546960;margin:1mm 0 5mm}
p{margin:2.5mm 0;orphans:3;widows:3;text-align:justify}li p{margin:0}
table{border-collapse:collapse;width:100%;margin:4mm 0 4.5mm;line-height:1.45;font-size:9.4pt}
table.short{break-inside:avoid}p:has(+table.short){break-inside:avoid;break-after:avoid}
thead{display:table-header-group}tr{break-inside:avoid}th,td{padding:1.7mm 2.8mm;border-bottom:.4pt solid #d0d9d2;vertical-align:top;overflow-wrap:anywhere}
th{color:#214c40;background:#edf2ed;border-top:.8pt solid #719181;font-weight:600}
hr{border:0;border-top:.5pt solid #9eb2a4;margin:5mm 0}ul,ol{padding-left:1.9em}
a{color:#145a55;text-decoration:underline;text-underline-offset:2px}code,pre{font-family:Consolas,"DejaVu Sans Mono",monospace;font-size:.92em}
pre{padding:3mm;border:1px solid #cbd6ce;border-left:2pt solid #789987;white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.45}
code{overflow-wrap:anywhere}blockquote{margin:3mm 0;padding:1mm 0 1mm 4mm;border-left:2pt solid #7d9c88;color:#465c51}
body{-webkit-print-color-adjust:exact;print-color-adjust:exact}
@media screen { html{background:#eef2ed}body{width:min(850px,96vw);margin:1em auto;padding:2em 3em;background:#fff}}
"""

ENGLISH_STYLE = """
@page { @top-left {content:"DAX Counterexample Lab";font:8pt Arial,sans-serif} }
html[lang="en"] body {font:11pt/1.46 Georgia,"Times New Roman",serif}
html[lang="en"] :is(h1,h2,h3,h4,h5,h6,th,.subtitle) {font-family:"Segoe UI",Arial,sans-serif}
html[lang="en"] h1 {font-size:23pt;letter-spacing:-.025em}
html[lang="en"] p {text-align:left}
html[lang="en"] :is(td,th) {overflow-wrap:normal}
@media print {
  html[lang="en"] table.short:has(th:nth-child(6)) :is(th,td) {padding-inline:1.5mm}
  html[lang="en"] hr {height:0;border:0;margin:0;break-after:page}
  html[lang="en"] hr+h2 {margin-top:0}
}
"""


def inline(text):
    pieces = []
    for part in INLINE.split(text):
        if part.startswith("`") and part.endswith("`"):
            pieces.append("<code>" + escape(part[1:-1]) + "</code>")
        elif part.startswith("[") and "](" in part and part.endswith(")"):
            label, url = part[1:-1].split("](", 1)
            if urlsplit(url).scheme in {"http", "https", "mailto"}:
                pieces.append('<a href="' + escape(url, quote=True) + '">' + escape(label) + "</a>")
            else:
                pieces.append(escape(label))
        elif part.startswith("**") and part.endswith("**"):
            pieces.append("<strong>" + escape(part[2:-2]) + "</strong>")
        else:
            pieces.append(escape(part))
    return "".join(pieces)


def cells(line):
    return [s.strip().replace(r"\|", "|") for s in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def to_html(markdown, language="zh-Hans"):
    """Render the headings, paragraphs, links, code, lists and pipe tables used here."""
    lines = markdown.replace("\r\n", "\n").splitlines()
    title = next((m.group(2) for line in lines if (m := HEADING.match(line)) and len(m.group(1)) == 1), "研究报告")
    output, i, after_title = [], 0, False
    while i < len(lines):
        line = lines[i].strip()
        i += 1
        if not line:
            continue
        heading = HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            output.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
            after_title = level == 1
        elif line.startswith("```"):
            code = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            output.append("<pre><code>" + escape("\n".join(code)) + "</code></pre>")
        elif "|" in line and i < len(lines) and all(DIVIDER.match(x) for x in cells(lines[i])):
            headers, rules = cells(line), cells(lines[i])
            i += 1
            table = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table.append(cells(lines[i]))
                i += 1
            def table_row(data, tag):
                if len(data) != len(headers):
                    raise ValueError(f"Expected {len(headers)} cells; got {len(data)}")
                pieces = []
                for val, rule in zip(data, rules, strict=True):
                    align = "center" if rule.startswith(":") and rule.endswith(":") else "right" if rule.endswith(":") else "left"
                    pieces.append(f'<{tag} style="text-align:{align}">{inline(val)}</{tag}>')
                return "<tr>" + "".join(pieces) + "</tr>"
            opening = '<table class="short">' if len(table) <= 7 else "<table>"
            output.append(opening + "<thead>" + table_row(headers, "th") + "</thead><tbody>" +
                          "".join(table_row(row, "td") for row in table) + "</tbody></table>")
        elif item := LIST.match(line):
            tag = "ol" if item.group(2) is not None else "ul"
            items = ["<li>" + inline(item.group(3)) + "</li>"]
            while i < len(lines) and (following := LIST.match(lines[i].strip())) and bool(following.group(2)) == (tag == "ol"):
                items.append("<li>" + inline(following.group(3)) + "</li>")
                i += 1
            output.append(f"<{tag}>" + "".join(items) + f"</{tag}>")
        elif re.fullmatch(r"[-*_]{3,}", line):
            output.append("<hr>")
        elif line.startswith("> "):
            output.append("<blockquote>" + inline(line[2:]) + "</blockquote>")
        else:
            paragraph = [line]
            while i < len(lines) and (extra := lines[i].strip()) and not (
                HEADING.match(extra) or LIST.match(extra) or extra.startswith(("|", "```", "> "))
            ):
                paragraph.append(extra)
                i += 1
            style = ' class="subtitle"' if after_title else ""
            output.append(f"<p{style}>" + inline(" ".join(paragraph)) + "</p>")
        if not heading:
            after_title = False
    style = STYLE + ENGLISH_STYLE if language == "en" else STYLE
    return (f'<!doctype html><html lang="{escape(language, quote=True)}"><head><meta charset="utf-8"><title>' +
            escape(title) + '</title><style>' + style + '</style></head><body>' + "\n".join(output) + '</body></html>')


def find_browser(explicit=None):
    if explicit:
        items = [explicit]
    else:
        items = [os.environ.get("DAXLAB_BROWSER")]
        for cmd in ("msedge", "microsoft-edge", "chromium", "chromium-browser", "google-chrome", "chrome"):
            items.append(shutil.which(cmd))
        for field in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            if os.environ.get(field):
                root = Path(os.environ[field])
                items.extend([root / "Microsoft/Edge/Application/msedge.exe", root / "Google/Chrome/Application/chrome.exe"])
        items.extend(["/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                      "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"])
    for item in items:
        if item and Path(item).is_file():
            return Path(item).resolve()
    raise RuntimeError("Install Edge/Chromium or pass --browser with its executable path.")


def render(source, target, browser=None, html=None):
    target = Path(target).resolve()
    source = Path(source).resolve()
    if source == target or (html and Path(html).resolve() in {source, target}):
        raise ValueError("Markdown, HTML and PDF paths must be different.")
    target.parent.mkdir(parents=True, exist_ok=True)
    language = "en" if source.parent.name == "en" else "zh-Hans"
    document = to_html(source.read_text(encoding="utf-8-sig"), language)
    if html:
        Path(html).write_text(document, encoding="utf-8")
    exe = find_browser(browser)
    # Existing browser sessions and user profiles are never reused.
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".render-") as stage:
        stage = Path(stage)
        page, pdf = stage / "paper.html", stage / "paper.pdf"
        page.write_text(document, encoding="utf-8")
        command = [str(exe), "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                   "--disable-background-networking", "--no-pdf-header-footer",
                   f"--user-data-dir={stage / 'profile'}", f"--print-to-pdf={pdf}", page.as_uri()]
        subprocess.run(command, check=True, timeout=100, capture_output=True)
        if not pdf.is_file() or not pdf.read_bytes().startswith(b"%PDF-"):
            raise RuntimeError("The browser did not produce a PDF.")
        pdf.replace(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=PAPER_DIR / "en" / "dax-counterexample-lab.md")
    parser.add_argument("--out", type=Path, help="Defaults to the PDF next to the source Markdown")
    parser.add_argument("--browser", type=Path)
    parser.add_argument("--html", type=Path, help="Also save the intermediate print HTML for inspection")
    args = parser.parse_args()
    destination = args.out or args.source.with_suffix(".pdf")
    render(args.source, destination, args.browser, args.html)
    print(destination.resolve())
