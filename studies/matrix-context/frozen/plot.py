"""Draw paired matrix scores from summary.json. Install matplotlib to regenerate the figure."""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle


HERE = Path(__file__).resolve().parent
LEDGERS = {"weights": "Unequal revenue weights", "zero-cost": "Zero revenue, positive cost",
           "cross-store": "Stores across months", "sparse": "Sparse trading days"}
MODELS = {"qwen": "Qwen2.5-Coder-7B-Instruct", "phi": "Phi-4-mini-instruct"}
FIELDS = {"fact": "Sales[SaleDate]", "dimension": "D[Date]"}
INK, MUTED, PASS, FAIL, EDGE = "#1d3038", "#465960", "#007b73", "#bac5c9", "#6b777d"


def draw(summary, output):
    """Draw one normalized count bar for each matrix configuration; scalar controls are omitted."""
    if summary["format"] != "dax-matrix-frozen-analysis/1":
        raise ValueError("Expected a frozen matrix analysis")
    rows = [c for c in summary["configurations"] if c["view"] == "matrix"]
    data = {(c["ledger"], c["model"], c["axis"]): c for c in rows}
    expected = {(ledger, model, axis) for ledger in LEDGERS for model in MODELS for axis in FIELDS}
    if set(data) != expected or len(rows) != len(expected):
        raise ValueError("Expected a unique matrix configuration for each ledger, draft and date field")

    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": INK, "hatch.linewidth": 0.8})
    fig, ax = plt.subplots(figsize=(11.8, 5.8))
    fig.subplots_adjust(left=.028, right=.972, bottom=.03, top=.97)
    ax.set(xlim=(0, 10.6), ylim=(0, 6))
    ax.axis("off")
    ax.text(0, 5.82, "Gross-margin accuracy by matrix date field", fontsize=20, weight="bold", va="top")
    ax.text(0, 5.33, "Two archived model drafts on four frozen synthetic ledgers",
            fontsize=12, color=MUTED, va="top")
    first_x, field_gap, model_gap, width = 2.72, 1.9, 4.05, 1.48
    ax.text(0, 4.37, "Ledger", fontsize=11, weight="bold")
    for i, model in enumerate(MODELS):
        start = first_x + i * model_gap
        ax.text(start + (field_gap + width) / 2, 4.76, MODELS[model], fontsize=13.5,
                ha="center", weight="bold")
        ax.plot([start, start + field_gap + width], [4.65, 4.65], color=EDGE, lw=.7)
        for j, axis in enumerate(FIELDS):
            ax.text(start + j * field_gap, 4.37, FIELDS[axis], fontsize=10.5, color=MUTED)

    for i, (ledger, name) in enumerate(LEDGERS.items()):
        y = 3.85 - i * .79
        ax.axhline(y + .33, color="#d5dde0", lw=.65)
        ax.text(0, y-.04, name, fontsize=11, va="center")
        for m, model in enumerate(MODELS):
            for j, axis in enumerate(FIELDS):
                r = data[ledger, model, axis]
                passed, scored, planned = r["passed"], r["scored"], r["expected"]
                if not 0 <= passed <= scored <= planned or planned == 0:
                    raise ValueError("Invalid matrix cell counts")
                x = first_x + m * model_gap + j * field_gap
                ax.text(x, y + .18, f"{passed}/{planned}", fontsize=12, weight="bold", va="top")
                if scored < planned:
                    ax.text(x + .62, y + .15, f"{scored} scored", fontsize=9, color=MUTED, va="top")
                start = x
                segments = ((passed, PASS, None), (scored - passed, FAIL, None),
                            (planned - scored, "white", "////"))
                for count, color, hatch in segments:
                    if count:
                        span = width * count / planned
                        ax.add_patch(Rectangle((start, y - .24), span, .13, facecolor=color,
                                               edgecolor=EDGE if hatch else "none", lw=.6, hatch=hatch))
                        start += span
    for x, label, color, hatch in ((0, "Passed", PASS, None), (1.40, "Scored and failed", FAIL, None),
                                   (3.80, "Unscored", "white", "////")):
        ax.add_patch(Rectangle((x, .72), .23, .14, facecolor=color, edgecolor=EDGE if hatch else "none",
                               hatch=hatch, lw=.6))
        ax.text(x + .32, .79, label, fontsize=10, va="center")
    ax.text(0, .32, "Labels give passed / planned matrix cells, including store-days, store subtotals and the grand total.",
            fontsize=10.5, color=MUTED, va="center")
    fig.savefig(output, dpi=180, facecolor="white", metadata={"Software": "DAX Counterexample Lab"})
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", type=Path, default=HERE / "summary.json")
    parser.add_argument("--out", type=Path, default=HERE / "matrix-results.png")
    args = parser.parse_args()
    draw(json.loads(args.summary.read_text(encoding="utf-8")), args.out)
