"""
Build the presentation (28 slides, about 20 minutes), in Vietnamese (default) or English.

Source  : vi  report/slides/project/      copy of https://claude.ai/artifact/TWkvRJZ3YUT9fKfvJCtMBE
          en  report/slides_en/project/   copy of https://claude.ai/artifact/MWAix8LNXHwdgMnbQ5r1NQ
          (deck.json = order, deck.css = shared style, slides/<id>.html; edit online or here and rebuild)
Figures : the slides reference uploaded images (/_blob/<id>); here they are mapped back to
          viz/figures/*.png, so run `python run_all.py viz` first.
Writes  : vi  report/Slides_TaiNhapVien_DaiThaoDuong.pdf + report/slides/ghi_chu_thuyet_trinh.md
          en  report/Slides_Readmission_Diabetes_EN.pdf  + report/slides_en/speaker_notes.md
          (one 1920x1080 page per slide; speaker notes with timings)
Run     : python report/slides/build_slides.py [vi|en|all]   (needs Google Chrome / Chromium)
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIGURES = ROOT / "viz" / "figures"

# Per language: deck folder, outputs, notes heading, and uploaded image id -> figure file
# (each online deck has its own uploaded copies of the figures)
LANGS = {
    "vi": {
        "dir": ROOT / "report" / "slides",
        "pdf": ROOT / "report" / "Slides_TaiNhapVien_DaiThaoDuong.pdf",
        "notes": "ghi_chu_thuyet_trinh.md", "notes_title": "Ghi chú thuyết trình",
        "blobs": {
            "fig00_system_overview_vi": "fig00_system_overview.png",
            "10dd0831e38cec11e75dab197e3ce91d": "fig01_missing_raw.png",
            "c54c725db3476bd99749083e648237f9": "fig02_encounters_per_patient.png",
            "e76f8bebf66f594966f6a4fffe51cb9f": "fig03_sample_flow.png",
            "fa814556656f50ca090fa249b61ad1fe": "fig05_star_schema.png",
            "949474323d7b56fe1243fbb9015ba358": "fig06_olap_rollup.png",
            "79a040dd755d9e86343b1ccae41531e8": "fig07_olap_drilldown.png",
            "00f49dd0ddd4dbe5f194bbece588f38f": "fig08_rate_and_events.png",
            "56708f916f0a0ea48387085a13b86d23": "fig09_forest_plot.png",
            "2ea4c7852f7a4a07053eedb54895af99": "fig04_missing_before_after.png",
            "1ed1648b23679933aa1f31a485f3636c": "figA1_olap_slice.png",
            "03f71da7970d1e36adf651cb9a3c189f": "figA2_olap_dice.png",
            "1f3407f801dfbefecac4ce33369a3407": "figA3_olap_drug_class.png",
        },
    },
    "en": {
        "dir": ROOT / "report" / "slides_en",
        "pdf": ROOT / "report" / "Slides_Readmission_Diabetes_EN.pdf",
        "notes": "speaker_notes.md", "notes_title": "Speaker notes",
        "blobs": {
            "fig00_system_overview_en": "fig00_system_overview.png",
            "6ad6a381f9e9f70f70f0815af4c418f1": "fig01_missing_raw.png",
            "962cf562c9737cf7cc7887497d847768": "fig02_encounters_per_patient.png",
            "74fbe6fc0c6e9cb8c14a204f824f797b": "fig03_sample_flow.png",
            "38d886038b39330eaee448020db29abd": "fig05_star_schema.png",
            "91eb8e63f96d5383f6dfae9a8bb4d5a2": "fig06_olap_rollup.png",
            "d35138ea4e535055d3d1e28c359b721e": "fig07_olap_drilldown.png",
            "0d42af8c4494505b6d359f43aa0f666c": "fig08_rate_and_events.png",
            "100c671a9c3a247af0d7102e32c1f394": "fig09_forest_plot.png",
            "f45e1b477471fa55361578018fe6b878": "fig04_missing_before_after.png",
            "ce7bff95a01ea90baaf3d0b6e77aa45c": "figA1_olap_slice.png",
            "05da80cde96bc6a51b932b31275ff964": "figA2_olap_dice.png",
            "e7ea15d18e4bd8c296bf8410e7298592": "figA3_olap_drug_class.png",
        },
    },
}
CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "google-chrome", "chromium", "chromium-browser", "chrome",
]
# Print setup: one slide per 1920x1080 page, no animation (show the final state)
# Browser defaults reset BEFORE the deck's CSS, so the deck's own margins still apply
RESET_CSS = "h1, h2, h3, p { margin: 0; }\n"
PRINT_CSS = """
@page { size: 1920px 1080px; margin: 0; }
html, body { margin: 0; counter-reset: page; }
section { width: 1920px; height: 1080px; position: relative; box-sizing: border-box;
          overflow: hidden; break-after: page; }
* { animation: none !important; }
"""


def find_chrome() -> str:
    for candidate in CHROME_CANDIDATES:
        path = shutil.which(candidate) or (candidate if Path(candidate).exists() else None)
        if path:
            return path
    raise FileNotFoundError("Google Chrome / Chromium not found: install it or edit CHROME_CANDIDATES")


def build(lang: str) -> None:
    cfg = LANGS[lang]
    project = cfg["dir"] / "project"
    html_file = cfg["dir"] / "slides_print.html"           # intermediate file (git-ignored)
    notes_file = cfg["dir"] / cfg["notes"]
    deck = json.loads((project / "deck.json").read_text(encoding="utf-8"))
    css = (project / "deck.css").read_text(encoding="utf-8")
    fonts = "".join(f'<link rel="stylesheet" href="{f["href"]}">' for f in deck["faces"].values() if "href" in f)

    body, notes = [], [f"# {cfg['notes_title']}: {deck['title']}", ""]
    for number, slide_id in enumerate(deck["order"], start=1):
        html = (project / "slides" / f"{slide_id}.html").read_text(encoding="utf-8")
        note = re.search(r"<aside>(.*?)</aside>", html, flags=re.S)
        title = re.search(r"<h[12][^>]*>(.*?)</h[12]>", html, flags=re.S)
        heading = re.sub(r"<[^>]+>", "", title.group(1)) if title else slide_id
        notes += [f"## Slide {number}. {heading}", "", note.group(1).strip() if note else "", ""]
        html = re.sub(r"<aside>.*?</aside>", "", html, flags=re.S)
        for blob, figure in cfg["blobs"].items():
            if f"/_blob/{blob}" in html:
                path = FIGURES / figure
                if not path.exists():
                    raise SystemExit(f"{path} not found: run `python run_all.py viz` first.")
                html = html.replace(f"/_blob/{blob}", path.as_uri())
        if "/_blob/" in html:
            raise SystemExit(f"Slide {slide_id}: image id not in the {lang} blob map.")
        body.append(html)

    html_file.write_text(
        f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8"><title>{deck["title"]}</title>'
        f"{fonts}<style>{RESET_CSS}{css}\n{PRINT_CSS}</style></head><body>{''.join(body)}</body></html>",
        encoding="utf-8")
    notes_file.write_text("\n".join(notes), encoding="utf-8")

    subprocess.run([find_chrome(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    "--allow-file-access-from-files", "--virtual-time-budget=5000",
                    f"--print-to-pdf={cfg['pdf']}", html_file.as_uri()],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"Written: {cfg['pdf']}\n         {notes_file}")


def main() -> None:
    arg = sys.argv[1] if len(sys.argv) > 1 else "vi"
    langs = list(LANGS) if arg == "all" else [arg]
    for lang in langs:
        if lang not in LANGS:
            raise SystemExit(f"Unknown language '{lang}': use vi, en or all.")
        build(lang)


if __name__ == "__main__":
    main()
