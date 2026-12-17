"""
Build the Vietnamese presentation (15 slides, about 15 minutes) from its source files.

Source  : report/slides/project/  (deck.json = order, deck.css = shared style, slides/<id>.html)
          A copy of the online deck https://claude.ai/artifact/TWkvRJZ3YUT9fKfvJCtMBE
          (edit there, or edit these files and rebuild).
Figures : the slides reference uploaded images (/_blob/<id>); here they are mapped back to
          viz/figures/*.png, so run `python run_all.py viz` first.
Writes  : report/Slides_TaiNhapVien_DaiThaoDuong.pdf   one 1920x1080 page per slide
          report/slides/ghi_chu_thuyet_trinh.md         speaker notes with timings
Run     : python report/slides/build_slides.py   (needs Google Chrome / Chromium)
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

SLIDES_DIR = Path(__file__).resolve().parent
ROOT = SLIDES_DIR.parents[1]
PROJECT = SLIDES_DIR / "project"
FIGURES = ROOT / "viz" / "figures"
HTML_FILE = SLIDES_DIR / "slides_print.html"            # intermediate file (git-ignored)
PDF_FILE = ROOT / "report" / "Slides_TaiNhapVien_DaiThaoDuong.pdf"
NOTES_FILE = SLIDES_DIR / "ghi_chu_thuyet_trinh.md"

# Uploaded image id in the online deck -> figure file in viz/figures
BLOB_TO_FIGURE = {
    "e76f8bebf66f594966f6a4fffe51cb9f": "fig03_sample_flow.png",
    "fa814556656f50ca090fa249b61ad1fe": "fig05_star_schema.png",
    "949474323d7b56fe1243fbb9015ba358": "fig06_olap_rollup.png",
    "79a040dd755d9e86343b1ccae41531e8": "fig07_olap_drilldown.png",
    "00f49dd0ddd4dbe5f194bbece588f38f": "fig08_rate_and_events.png",
    "56708f916f0a0ea48387085a13b86d23": "fig09_forest_plot.png",
}
CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "google-chrome", "chromium", "chromium-browser", "chrome",
]
# Print setup: one slide per 1920x1080 page, no animation (show the final state)
PRINT_CSS = """
@page { size: 1920px 1080px; margin: 0; }
html, body { margin: 0; counter-reset: page; }
section { width: 1920px; height: 1080px; position: relative; box-sizing: border-box;
          overflow: hidden; break-after: page; }
h1, h2, h3, p { margin: 0; }
* { animation: none !important; }
"""


def find_chrome() -> str:
    for candidate in CHROME_CANDIDATES:
        path = shutil.which(candidate) or (candidate if Path(candidate).exists() else None)
        if path:
            return path
    raise FileNotFoundError("Google Chrome / Chromium not found: install it or edit CHROME_CANDIDATES")


def main() -> None:
    deck = json.loads((PROJECT / "deck.json").read_text(encoding="utf-8"))
    css = (PROJECT / "deck.css").read_text(encoding="utf-8")
    fonts = "".join(f'<link rel="stylesheet" href="{f["href"]}">' for f in deck["faces"].values() if "href" in f)

    body, notes = [], [f"# Ghi chú thuyết trình: {deck['title']}", ""]
    for number, slide_id in enumerate(deck["order"], start=1):
        html = (PROJECT / "slides" / f"{slide_id}.html").read_text(encoding="utf-8")
        note = re.search(r"<aside>(.*?)</aside>", html, flags=re.S)
        title = re.search(r"<h[12][^>]*>(.*?)</h[12]>", html, flags=re.S)
        heading = re.sub(r"<[^>]+>", "", title.group(1)) if title else slide_id
        notes += [f"## Slide {number}. {heading}", "", note.group(1).strip() if note else "", ""]
        html = re.sub(r"<aside>.*?</aside>", "", html, flags=re.S)
        for blob, figure in BLOB_TO_FIGURE.items():
            if f"/_blob/{blob}" in html:
                path = FIGURES / figure
                if not path.exists():
                    raise SystemExit(f"{path} not found: run `python run_all.py viz` first.")
                html = html.replace(f"/_blob/{blob}", path.as_uri())
        body.append(html)

    HTML_FILE.write_text(
        f'<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>{deck["title"]}</title>'
        f"{fonts}<style>{css}\n{PRINT_CSS}</style></head><body>{''.join(body)}</body></html>",
        encoding="utf-8")
    NOTES_FILE.write_text("\n".join(notes), encoding="utf-8")

    subprocess.run([find_chrome(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    "--allow-file-access-from-files", "--virtual-time-budget=5000",
                    f"--print-to-pdf={PDF_FILE}", HTML_FILE.as_uri()],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"Written: {PDF_FILE}\n         {NOTES_FILE}")


if __name__ == "__main__":
    main()
