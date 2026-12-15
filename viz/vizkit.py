"""
Shared helpers for the report figures and tables (Pair C).

- Okabe-Ito colours (colour-blind safe); grey for context, blue to highlight.
- Number format: 101,766 and 11.39% (comma for thousands, dot for decimals).
- save_figure(): PNG at 300 dpi + SVG.   save_table(): CSV + Markdown.   save_data(): CSV.
- CATALOG: every figure/table registers one entry; make_charts.py writes the
  index (viz/README.md) from it.

Nothing in this file reads project data.
"""
import sys
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

VIZ_DIR = Path(__file__).resolve().parent
ROOT = VIZ_DIR.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from common import FIGURES_DIR  # noqa: E402  (viz/figures)

TABLES_DIR = VIZ_DIR / "tables"

# --- colours (Okabe-Ito) ---------------------------------------------------------
BLUE = "#0072B2"        # highlight / main series
ORANGE = "#E69F00"      # second category (used sparingly)
GREY = "#9A9A9A"        # context
LIGHT = "#E6E6E6"       # grid
INK = "#222222"         # text
MUTED = "#555555"       # secondary text

plt.rcParams.update({
    "font.family": "DejaVu Sans",          # bundled with matplotlib, same on every machine
    "font.size": 9,
    "axes.titlesize": 10.5,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.labelcolor": INK,
    "axes.edgecolor": "#BBBBBB",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "xtick.color": MUTED,
    "ytick.color": INK,
    "text.color": INK,
    "figure.dpi": 100,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.15,
    "svg.fonttype": "path",
})


# --- number format -----------------------------------------------------------------------
def fmt_int(x) -> str:
    """101766 -> '101,766'"""
    return f"{int(round(x)):,}"


def fmt_num(x, digits: int = 2) -> str:
    """3.8312 -> '3.83'"""
    return f"{x:,.{digits}f}"


def fmt_pct(share, digits: int = 1) -> str:
    """0.11389 -> '11.4%'  (input is a share 0-1)"""
    return f"{100 * share:,.{digits}f}%"


def pct_axis(v, _=None) -> str:
    """Axis tick label for values already in percent."""
    return f"{v:g}%"


# --- saving ----------------------------------------------------------------------------
def save_figure(fig, name: str) -> list[str]:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    files = []
    for ext in ("png", "svg"):
        fig.savefig(FIGURES_DIR / f"{name}.{ext}", facecolor="white")
        files.append(f"viz/figures/{name}.{ext}")
    plt.close(fig)
    return files


def markdown_table(df: pd.DataFrame, align: list[str] | None = None) -> str:
    align = align or ["---"] * len(df.columns)
    lines = ["| " + " | ".join(df.columns) + " |", "|" + "|".join(align) + "|"]
    for row in df.itertuples(index=False):
        lines.append("| " + " | ".join("" if pd.isna(v) else str(v) for v in row) + " |")
    return "\n".join(lines)


def save_table(numbers: pd.DataFrame, formatted: pd.DataFrame, name: str, title: str,
               note: str = "", align: list[str] | None = None) -> list[str]:
    """numbers -> CSV (raw values, for re-use); formatted -> Markdown (for the report)."""
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    numbers.to_csv(TABLES_DIR / f"{name}.csv", index=False)
    text = f"**{title}**\n\n{markdown_table(formatted, align)}\n"
    if note:
        text += f"\n{note}\n"
    (TABLES_DIR / f"{name}.md").write_text(text, encoding="utf-8")
    return [f"viz/tables/{name}.csv", f"viz/tables/{name}.md"]


def save_data(df: pd.DataFrame, name: str) -> str:
    """CSV with the numbers behind a figure (editable / re-usable)."""
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(TABLES_DIR / f"{name}.csv", index=False)
    return f"viz/tables/{name}.csv"


# --- catalog (index of figures and tables) ---------------------------------------------
@dataclass
class Entry:
    id: str                 # e.g. "Figure 1"
    title: str
    files: list[str]
    source: str             # input files / queries
    denominator: str
    user: str
    question: str
    decision: str           # decision, or which records to review
    placement: str          # "Main report" / "Appendix"
    section: str
    caption: str = ""


CATALOG: list[Entry] = []
CHECKS: list[dict] = []     # {"check", "result", "ok"}


def register(entry: Entry) -> None:
    CATALOG.append(entry)


def check(name: str, ok: bool, result: str) -> None:
    """Record a verification; stop the run if it fails."""
    CHECKS.append({"check": name, "result": result, "ok": bool(ok)})
    print(f"  [{'OK  ' if ok else 'FAIL'}] {name}: {result}")
    if not ok:
        raise AssertionError(f"check failed: {name} ({result})")


def note(name: str, result: str) -> None:
    """Record a difference or remark that is not a failure."""
    CHECKS.append({"check": name, "result": result, "ok": None})
    print(f"  [NOTE] {name}: {result}")


def footer(fig, text: str, y: float = -0.02) -> None:
    """Small source / denominator line under a figure."""
    fig.text(0.0, y, text, ha="left", va="top", fontsize=7.5, color=MUTED, wrap=True)
