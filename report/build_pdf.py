"""
Build the PDF report, in Vietnamese (default) or English:
    report/report_vi.md -> report/BaoCao_TaiNhapVien_DaiThaoDuong.pdf
    report/report_en.md -> report/Report_Readmission_Diabetes_EN.pdf

How it works
  1. Convert the report (Markdown) to HTML with the `markdown` library.
  2. Add a cover page, a table of contents and print styling (A4, page numbers).
  3. Print the HTML to PDF with headless Google Chrome / Chromium.

The figures are read from viz/figures/ (run `python run_all.py viz` first).
Fill in INSTRUCTOR and MEMBERS below, then run:
    python report/build_pdf.py        (Vietnamese)
    python report/build_pdf.py en     (English)
    python report/build_pdf.py all    (both)
"""
import html
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import markdown

REPORT_DIR = Path(__file__).resolve().parent

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",   # macOS
    "google-chrome", "chromium", "chromium-browser", "chrome",        # Linux / PATH
]

# ---------------------------------------------------------------------------
# Cover page: fill in the names (same for both languages). Empty values are left out.
# ---------------------------------------------------------------------------
INSTRUCTOR = ""                                   # e.g. "TS. Nguyễn Văn A"
MEMBERS = {"A": "", "B": "", "C": ""}             # member names per pair
LINKS = [("Code", "https://github.com/cuongbui312/diabetes"),
         ("Dashboard", "https://hust-diabetes.streamlit.app")]

LANGS = {
    "vi": {
        "source": "report_vi.md", "pdf": "BaoCao_TaiNhapVien_DaiThaoDuong.pdf", "html_lang": "vi",
        "course": "Học phần: Lưu trữ và quản trị dữ liệu",
        "topic": "Chủ đề 1: Ứng dụng thống kê trong y học: phân tích dữ liệu lâm sàng và dịch tễ",
        "question": ("Ở bệnh nhân đái tháo đường nhập viện, số lần nhập viện nội trú trong 12 tháng trước có "
                     "liên quan đến tái nhập viện trong vòng 30 ngày sau xuất viện không, sau khi hiệu chỉnh theo tuổi?"),
        "team": [("Cặp A", "Kỹ thuật dữ liệu: thu thập, tích hợp, làm sạch, chất lượng, kho hình sao"),
                 ("Cặp B", "Thống kê: bảng kết quả chính, hồi quy logistic"),
                 ("Cặp C", "Trực quan và truyền thông: hình, dashboard, báo cáo")],
        "labels": {"team": "Nhóm", "role": "Nhiệm vụ", "members": "Thành viên", "instructor": "Giảng viên",
                   "date": "Ngày", "contents": "Mục lục", "Code": "Mã nguồn", "Dashboard": "Dashboard"},
        "date_format": "%d/%m/%Y",
    },
    "en": {
        "source": "report_en.md", "pdf": "Report_Readmission_Diabetes_EN.pdf", "html_lang": "en",
        "course": "Course: Data Storage and Management",
        "topic": "Topic 1: Statistics application in medicine: clinical and epidemiological data analysis",
        "question": ("Among patients with diabetes admitted to hospital, is the number of inpatient admissions in "
                     "the previous 12 months associated with readmission within 30 days of discharge, after "
                     "adjusting for age?"),
        "team": [("Pair A", "Data engineering: collection, integration, cleaning, quality, star schema"),
                 ("Pair B", "Statistics: main results table, logistic regression"),
                 ("Pair C", "Visualization & communication: figures, dashboard, report")],
        "labels": {"team": "Team", "role": "Responsibility", "members": "Members", "instructor": "Instructor",
                   "date": "Date", "contents": "Contents", "Code": "Code", "Dashboard": "Dashboard"},
        "date_format": "%d %B %Y",
    },
}

CSS = """
@page { size: A4; margin: 18mm 16mm 18mm 16mm; }
body { font-family: -apple-system, "Helvetica Neue", Arial, sans-serif; font-size: 10.5pt;
       line-height: 1.5; color: #222; }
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
blockquote { border-left: 4px solid #0072B2; margin: 3mm 0; padding: 1mm 4mm; background: #eef5fb; }
img { max-width: 100%; max-height: 120mm; display: block; margin: 4mm auto 1mm; }
p:has(> img) { break-inside: avoid; break-after: avoid; margin: 0; }
p:has(> img) + p { font-size: 8.5pt; color: #555; margin: 0 0 5mm; }
table + p > em:only-child { font-size: 8.5pt; color: #555; }
a { color: #0072B2; }
/* cover */
.cover { height: 250mm; display: flex; flex-direction: column; justify-content: center; }
.cover .course { color: #0072B2; font-weight: 600; }
.cover h1 { font-size: 24pt; margin: 6mm 0; }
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
"""


def find_chrome() -> str:
    for candidate in CHROME_CANDIDATES:
        path = shutil.which(candidate) or (candidate if Path(candidate).exists() else None)
        if path:
            return path
    raise FileNotFoundError("Google Chrome / Chromium not found: install it or edit CHROME_CANDIDATES")


def cover_html(cfg: dict, title: str, intro_html: str) -> str:
    lab = cfg["labels"]
    names = list(MEMBERS.values())
    has_names = any(names)
    header = (f"<tr><th>{lab['team']}</th><th>{lab['role']}</th>"
              + (f"<th>{lab['members']}</th>" if has_names else "") + "</tr>")
    rows = ""
    for (pair, role), member in zip(cfg["team"], names):
        names_cell = f"<td>{html.escape(member)}</td>" if has_names else ""
        rows += f"<tr><td><b>{html.escape(pair)}</b></td><td>{html.escape(role)}</td>{names_cell}</tr>"
    instructor = f"<div>{lab['instructor']}: <b>{html.escape(INSTRUCTOR)}</b></div>" if INSTRUCTOR else ""
    links = "".join(f"<div>{html.escape(lab[k])}: <a href='{v}'>{v}</a></div>" for k, v in LINKS)
    return f"""
    <section class="cover">
      <div class="course">{html.escape(cfg['course'])}<br>{html.escape(cfg['topic'])}</div>
      <h1>{html.escape(title)}</h1>
      <div class="question">{html.escape(cfg['question'])}</div>
      <table>{header}{rows}</table>
      <div class="meta">{intro_html}{instructor}{links}<div>{lab['date']}: {date.today().strftime(cfg['date_format'])}</div></div>
    </section>"""


def build(lang: str) -> None:
    cfg = LANGS[lang]
    source = REPORT_DIR / cfg["source"]
    html_file = REPORT_DIR / f"report_{lang}_print.html"      # intermediate file (git-ignored)
    pdf_file = REPORT_DIR / cfg["pdf"]

    text = source.read_text(encoding="utf-8")
    # Title line and the short intro before section 1 go on the cover; the rest is the body
    first_line, rest = text.split("\n", 1)
    title = first_line.lstrip("# ").strip()
    intro, body = rest.split("\n## 1.", 1)
    body = "## 1." + body
    intro_html = markdown.markdown(intro)

    md = markdown.Markdown(extensions=["tables", "toc", "sane_lists"],
                           extension_configs={"toc": {"toc_depth": "2-3"}})
    body_html = md.convert(body)
    page = f"""<!DOCTYPE html>
<html lang="{cfg['html_lang']}"><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>{CSS}</style></head><body>
{cover_html(cfg, title, intro_html)}
<section class="toc-page"><h2>{cfg['labels']['contents']}</h2><div class="toc">{md.toc}</div></section>
{body_html}
</body></html>"""
    html_file.write_text(page, encoding="utf-8")

    subprocess.run([find_chrome(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf_file}", html_file.as_uri()],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"Written: {pdf_file}")


def main() -> None:
    if not (REPORT_DIR.parent / "viz" / "figures" / "fig09_forest_plot.png").exists():
        raise SystemExit("Figures not found in viz/figures/: run `python run_all.py viz` first.")
    arg = sys.argv[1] if len(sys.argv) > 1 else "vi"
    langs = list(LANGS) if arg == "all" else [arg]
    for lang in langs:
        if lang not in LANGS:
            raise SystemExit(f"Unknown language '{lang}': use vi, en or all.")
        build(lang)


if __name__ == "__main__":
    main()
