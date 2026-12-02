"""
Build the PDF report for submission: report/report.md -> report/Diabetes_Readmission_Report.pdf

How it works
  1. Convert report.md (Markdown) to HTML with the `markdown` library.
  2. Add a cover page, a table of contents and print styling (A4, page numbers).
  3. Print the HTML to PDF with headless Google Chrome (installed on the laptop).

Edit the COVER settings below (course, instructor, team names), then run:
    python report/build_pdf.py
"""
import html
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path

import markdown

REPORT_DIR = Path(__file__).resolve().parent
SOURCE = REPORT_DIR / "report.md"
HTML_FILE = REPORT_DIR / "report_print.html"          # intermediate file (git-ignored)
PDF_FILE = REPORT_DIR / "Diabetes_Readmission_Report.pdf"

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",   # macOS
    "google-chrome", "chromium", "chromium-browser", "chrome",        # Linux / PATH
]

# ---------------------------------------------------------------------------
# Cover page — fill in the names. Empty values are simply left out.
# ---------------------------------------------------------------------------
COVER = {
    "course": "Data Storage and Management (Lưu trữ và quản trị dữ liệu)",
    "topic": "Topic 1 — Statistics application in medicine: clinical and epidemiological data analysis",
    "instructor": "",                      # e.g. "Dr. Nguyen Van A"
    "team": [                              # (pair, responsibility, member names)
        ("Pair A", "Data engineering: collection, integration, cleaning, quality, star schema", ""),
        ("Pair B", "Statistics: tests, regression, missing & correlated data, treatment effect, risk model", ""),
        ("Pair C", "Visualization & communication: charts, dashboard, report", ""),
    ],
    "links": [
        ("Code", "https://github.com/cuongbui312/diabetes"),
    ],
}

CSS = """
@page { size: A4; margin: 18mm 16mm 18mm 16mm;
        @bottom-center { content: counter(page); font-size: 9pt; color: #777; } }
@page :first { @bottom-center { content: none; } }
body { font-family: -apple-system, "Helvetica Neue", Arial, sans-serif; font-size: 10.5pt;
       line-height: 1.45; color: #222; }
h1 { font-size: 20pt; color: #0b3c5d; margin: 0 0 6mm; }
h2 { font-size: 15pt; color: #0b3c5d; border-bottom: 2px solid #0072B2; padding-bottom: 2mm;
     margin-top: 0; break-before: page; }
h3 { font-size: 12pt; color: #0b3c5d; margin: 6mm 0 2mm; break-after: avoid; }
p, li { orphans: 3; widows: 3; }
table { border-collapse: collapse; width: 100%; margin: 3mm 0 4mm; font-size: 9pt; break-inside: avoid; }
th { background: #0b3c5d; color: white; text-align: left; padding: 4px 6px; }
td { border-bottom: 1px solid #ddd; padding: 3px 6px; vertical-align: top; }
tr:nth-child(even) td { background: #f5f8fb; }
code { font-family: Menlo, Consolas, monospace; font-size: 8.5pt; background: #f2f2f2;
       padding: 0 2px; border-radius: 2px; }
pre { background: #f2f2f2; padding: 3mm; font-size: 8.5pt; white-space: pre-wrap; break-inside: avoid; }
pre code { background: none; }
blockquote { border-left: 4px solid #0072B2; margin: 3mm 0; padding: 1mm 4mm; background: #eef5fb;
             font-style: italic; }
img { max-width: 100%; max-height: 125mm; display: block; margin: 4mm auto 1mm; }
img[src*="dashboard"] { max-height: 98mm; border: 1px solid #ccc; }   /* two screenshots per page */
p:has(> img) { break-inside: avoid; break-after: avoid; margin: 0; }
p:has(> img) + p { font-size: 8.5pt; color: #555; text-align: center; margin: 0 0 5mm; }
hr { display: none; }
/* cover */
.cover { height: 250mm; display: flex; flex-direction: column; justify-content: center; }
.cover .course { color: #0072B2; font-weight: 600; letter-spacing: 0.3px; }
.cover h1 { font-size: 26pt; margin: 6mm 0; }
.cover .question { font-size: 12pt; border-left: 4px solid #0072B2; padding-left: 4mm; color: #333; }
.cover table { margin-top: 10mm; }
.cover .meta { margin-top: 10mm; color: #555; font-size: 9.5pt; }
/* table of contents */
.toc-page { break-before: page; }
.toc-page h2 { break-before: avoid; }
.toc ul { list-style: none; padding-left: 0; }
.toc ul ul { padding-left: 6mm; }
.toc li { margin: 1.2mm 0; }
.toc a { color: #222; text-decoration: none; }
a { color: #0072B2; }
"""


def find_chrome() -> str:
    for candidate in CHROME_CANDIDATES:
        path = shutil.which(candidate) or (candidate if Path(candidate).exists() else None)
        if path:
            return path
    raise FileNotFoundError("Google Chrome / Chromium not found — install it or edit CHROME_CANDIDATES")


def cover_html(title: str, question: str, intro_html: str) -> str:
    has_names = any(names for _, _, names in COVER["team"])
    header = "<tr><th>Team</th><th>Responsibility</th>" + ("<th>Members</th>" if has_names else "") + "</tr>"
    rows = ""
    for pair, role, names in COVER["team"]:
        names_cell = f"<td>{html.escape(names)}</td>" if has_names else ""
        rows += f"<tr><td><b>{html.escape(pair)}</b></td><td>{html.escape(role)}</td>{names_cell}</tr>"
    instructor = f"<div>Instructor: <b>{html.escape(COVER['instructor'])}</b></div>" if COVER["instructor"] else ""
    links = "".join(f"<div>{html.escape(k)}: <a href='{v}'>{v}</a></div>" for k, v in COVER["links"])
    return f"""
    <section class="cover">
      <div class="course">{html.escape(COVER['course'])}<br>{html.escape(COVER['topic'])}</div>
      <h1>{html.escape(title)}</h1>
      <div class="question">{html.escape(question)}</div>
      <table>{header}{rows}</table>
      <div class="meta">{intro_html}{instructor}{links}<div>Date: {date.today():%d %B %Y}</div></div>
    </section>"""


def fix_list_indents(text: str) -> str:
    """
    GitHub accepts nested lists indented by 2-3 spaces; Python-Markdown needs 4.
    Map the indents used in report.md (2, 3 -> 4; 4, 5 -> 8), outside code blocks,
    so nested bullets stay nested in the PDF, and put a blank line between a
    paragraph and the list that follows it. report.md itself is not changed.
    """
    mapping = {2: 4, 3: 4, 4: 8, 5: 8}
    out, in_code = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            in_code = not in_code
        n = len(line) - len(line.lstrip(" "))
        if not in_code and line.strip() and n in mapping:
            line = " " * mapping[n] + line.lstrip(" ")
        # Python-Markdown also needs a blank line between a paragraph and a list
        is_list_item = bool(re.match(r"\s*([-*]|\d+\.) ", line))
        previous = out[-1] if out else ""
        previous_is_paragraph = (previous.strip() and not previous.startswith((" ", "|", "#", ">"))
                                 and not re.match(r"([-*]|\d+\.) ", previous))
        if not in_code and is_list_item and n == 0 and previous_is_paragraph:
            out.append("")
        out.append(line)
    return "\n".join(out)


def main() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    # The title line and the short intro before section 1 go on the cover; the rest is the body.
    first_line, rest = text.split("\n", 1)
    title = first_line.lstrip("# ").strip()
    intro, body = rest.split("\n## 1.", 1)
    body = "## 1." + body
    # The course line is already on the cover; keep the dataset / benchmark lines
    intro = "\n".join(line for line in intro.splitlines()
                       if line.strip() != "---" and not line.startswith("**Data Storage"))
    intro_html = markdown.markdown(intro)
    question = ("Which diabetic inpatients are at high risk of 30-day readmission, and is in-hospital "
                "diabetes management (HbA1c testing, medication changes) associated with lower readmission?")

    md = markdown.Markdown(extensions=["tables", "fenced_code", "toc", "sane_lists"],
                           extension_configs={"toc": {"toc_depth": "2-3"}})
    body_html = md.convert(fix_list_indents(body))
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>{CSS}</style></head><body>
{cover_html(title, question, intro_html)}
<section class="toc-page"><h2>Contents</h2><div class="toc">{md.toc}</div></section>
{body_html}
</body></html>"""
    HTML_FILE.write_text(page, encoding="utf-8")

    subprocess.run([find_chrome(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={PDF_FILE}", HTML_FILE.as_uri()],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"Written: {PDF_FILE}")


if __name__ == "__main__":
    main()
