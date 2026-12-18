"""
Export the presentation to editable PowerPoint (.pptx), in Vietnamese (default) or English.

Source  : the same slide files as build_slides.py (report/slides/project/, report/slides_en/project/).
How     : Chrome lays out every slide at 1920x1080 (font Arial, so the measured text boxes match
          PowerPoint); a small script reads the position, size and style of every text block,
          box, table and figure; python-pptx then rebuilds each slide from native objects:
          text boxes, shapes, tables and pictures (figures from viz/figures/*.png).
          Speaker notes (the <aside> of each slide, with timings) go into the notes pane.
Writes  : vi  report/Slides_TaiNhapVien_DaiThaoDuong.pptx
          en  report/Slides_Readmission_Diabetes_EN.pptx
Run     : python report/slides/build_pptx.py [vi|en|all]   (needs Google Chrome and python-pptx)
"""
import base64
import html as htmllib
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_slides import FIGURES, LANGS, PRINT_CSS, RESET_CSS, find_chrome  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = {"vi": ROOT / "report" / "Slides_TaiNhapVien_DaiThaoDuong.pptx",
          "en": ROOT / "report" / "Slides_Readmission_Diabetes_EN.pptx"}
FONT = "Arial"                 # installed with Office on Windows and macOS; covers Vietnamese
EMU_PER_PX = 6350              # 1920 px = 13.333 in = 12,192,000 EMU; 1 px = 0.5 pt
WIDTH_SLACK = 1.02             # a little room so PowerPoint does not wrap a line earlier than Chrome
ALIGN = {"left": PP_ALIGN.LEFT, "start": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER,
         "right": PP_ALIGN.RIGHT, "end": PP_ALIGN.RIGHT, "justify": PP_ALIGN.LEFT}

# Runs in the page after layout; writes the measured slides as base64 JSON into <textarea id="out">
EXTRACT_JS = r"""
window.addEventListener('load', () => {
  const INLINE = new Set(['B','STRONG','I','EM','A','SPAN','BR','SUB','SUP','CODE','SMALL']);
  const px = v => parseFloat(v) || 0;
  const col = c => {
    const m = (c || '').match(/rgba?\(([^)]+)\)/); if (!m) return null;
    const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(parseFloat);
    if (p.length > 3 && p[3] === 0) return null;
    return p.slice(0, 3).map(x => Math.round(x).toString(16).padStart(2, '0')).join('').toUpperCase();
  };
  const isLeaf = el => {
    let text = false;
    for (const n of el.childNodes) {
      if (n.nodeType === 3 && n.textContent.trim()) text = true;
      else if (n.nodeType === 1) {
        if (!INLINE.has(n.tagName)) return false;
        if (n.textContent.trim()) text = true;
      }
    }
    return text;
  };
  const style = (el, t) => {
    const s = getComputedStyle(el);
    if (s.textTransform === 'uppercase') t = t.toUpperCase();
    const a = el.closest('a');
    return {t, b: parseInt(s.fontWeight) >= 600, i: s.fontStyle === 'italic', c: col(s.color),
            sz: px(s.fontSize), u: s.textDecorationLine.includes('underline'),
            ls: s.letterSpacing === 'normal' ? 0 : px(s.letterSpacing), href: a ? a.href : null};
  };
  const runs = (el, out) => {
    for (const n of el.childNodes) {
      if (n.nodeType === 3) {
        const t = n.textContent.replace(/\s+/g, ' ');
        if (t) out.push(style(n.parentElement, t));
      } else if (n.nodeType === 1) {
        if (n.tagName === 'BR') out.push({br: true}); else runs(n, out);
      }
    }
    return out;
  };
  const trim = rs => {
    while (rs.length && !rs[0].br && !rs[0].t.trim()) rs.shift();
    while (rs.length && !rs[rs.length - 1].br && !rs[rs.length - 1].t.trim()) rs.pop();
    if (rs.length && rs[0].t) rs[0].t = rs[0].t.replace(/^\s+/, '');
    if (rs.length && rs[rs.length - 1].t) rs[rs.length - 1].t = rs[rs.length - 1].t.replace(/\s+$/, '');
    return rs;
  };
  const content = (el, o) => {
    const s = getComputedStyle(el), r = el.getBoundingClientRect();
    const l = px(s.borderLeftWidth) + px(s.paddingLeft), t = px(s.borderTopWidth) + px(s.paddingTop);
    const rr = px(s.borderRightWidth) + px(s.paddingRight), b = px(s.borderBottomWidth) + px(s.paddingBottom);
    return {x: r.left - o.left + l, y: r.top - o.top + t, w: r.width - l - rr, h: r.height - t - b};
  };
  const textItem = (el, o, rs) => {
    const s = getComputedStyle(el);
    const lh = s.lineHeight === 'normal' ? 1.2 * px(s.fontSize) : px(s.lineHeight);
    const item = Object.assign({type: 'text', runs: trim(rs), align: s.textAlign, lh,
                                nowrap: s.whiteSpace === 'nowrap'}, content(el, o));
    if (el.tagName === 'LI') {
      const ul = el.parentElement, pad = px(getComputedStyle(ul).paddingLeft);
      item.x -= pad; item.w += pad; item.bullet = pad; item.bulletColor = col(s.color);
    }
    return item;
  };
  const box = (el, o) => {
    const s = getComputedStyle(el), r = el.getBoundingClientRect();
    const x = r.left - o.left, y = r.top - o.top, w = r.width, h = r.height;
    const side = ['Top', 'Right', 'Bottom', 'Left'].map(k => ({w: s['border' + k + 'Style'] === 'none' ? 0 : px(s['border' + k + 'Width']), c: col(s['border' + k + 'Color'])}));
    const fill = col(s.backgroundColor);
    if (!fill && !side.some(b => b.w > 0)) return [];
    const out = [];
    const all = side.every(b => b.w > 0 && b.c), m = all ? Math.min(...side.map(b => b.w)) : 0;
    const minSide = all ? side.find(b => b.w === m) : null;
    out.push({type: 'box', x, y, w, h, fill, radius: px(s.borderTopLeftRadius) || px(s.borderTopRightRadius),
              line: all ? {w: m, c: minSide.c} : null});
    const [T, R, B, L] = side;
    const strips = [[T, x, y, w, T.w], [R, x + w - R.w, y, R.w, h], [B, x, y + h - B.w, w, B.w], [L, x, y, L.w, h]];
    for (const [b, sx, sy, sw, sh] of strips)
      if (b.w > m && b.c) out.push({type: 'box', x: sx, y: sy, w: sw, h: sh, fill: b.c, radius: 0, line: null});
    if (!fill && !all) out.shift();
    return out;
  };
  const table = (el, o) => {
    const r = el.getBoundingClientRect();
    const rows = [...el.rows].map(tr => ({h: tr.getBoundingClientRect().height, cells: [...tr.cells].map(td => {
      const s = getComputedStyle(td);
      const side = ['Top', 'Right', 'Bottom', 'Left'].map(k => s['border' + k + 'Style'] === 'none' ? null : {w: px(s['border' + k + 'Width']), c: col(s['border' + k + 'Color'])});
      return {w: td.getBoundingClientRect().width, runs: trim(runs(td, [])), align: s.textAlign,
              fill: col(s.backgroundColor) || col(getComputedStyle(tr).backgroundColor), borders: side,
              pad: ['Top', 'Right', 'Bottom', 'Left'].map(k => px(s['padding' + k])),
              valign: s.verticalAlign, lh: s.lineHeight === 'normal' ? 1.2 * px(s.fontSize) : px(s.lineHeight)};
    })}));
    return {type: 'table', x: r.left - o.left, y: r.top - o.top, w: r.width, h: r.height, rows};
  };
  const image = (el, o) => {
    const c = content(el, o), s = getComputedStyle(el), nw = el.naturalWidth, nh = el.naturalHeight;
    let {x, y, w, h} = c;
    if (s.objectFit === 'contain' && nw && nh) {
      const k = Math.min(w / nw, h / nh), dw = nw * k, dh = nh * k;
      x += (w - dw) / 2; y += (h - dh) / 2; w = dw; h = dh;
    }
    return {type: 'image', src: el.src, alt: el.alt || '', x, y, w, h};
  };
  const slides = [...document.querySelectorAll('body > section')].map((sec, i) => {
    const o = sec.getBoundingClientRect(), items = [];
    const walk = el => {
      const s = getComputedStyle(el);
      if (s.display === 'none' || s.visibility === 'hidden' || el.tagName === 'ASIDE') return;
      if (el.tagName === 'TABLE') { items.push(table(el, o)); return; }
      if (el.tagName === 'IMG') { items.push(image(el, o)); return; }
      if (el !== sec) items.push(...box(el, o));
      if (el.classList.contains('pg')) { items.push(textItem(el, o, [style(el, String(i + 1))])); return; }
      if (isLeaf(el)) { items.push(textItem(el, o, runs(el, []))); return; }
      for (const c of el.children) walk(c);
    };
    walk(sec);
    return {id: sec.id, bg: col(getComputedStyle(sec).backgroundColor), items};
  });
  const out = document.createElement('textarea');
  out.id = 'out';
  out.textContent = btoa(unescape(encodeURIComponent(JSON.stringify(slides))));
  document.body.appendChild(out);
});
"""
FONT_CSS = "* { font-family: Arial, sans-serif !important; }\n"


def measure(lang: str) -> tuple[list, list, str]:
    """Lay out the slides in Chrome and return (measured slides, speaker notes, deck title)."""
    cfg = LANGS[lang]
    project = cfg["dir"] / "project"
    deck = json.loads((project / "deck.json").read_text(encoding="utf-8"))
    css = (project / "deck.css").read_text(encoding="utf-8")
    body, notes = [], []
    for slide_id in deck["order"]:
        html = (project / "slides" / f"{slide_id}.html").read_text(encoding="utf-8")
        note = re.search(r"<aside>(.*?)</aside>", html, flags=re.S)
        notes.append(htmllib.unescape(re.sub(r"<[^>]+>", "", note.group(1))).strip() if note else "")
        html = re.sub(r"<aside>.*?</aside>", "", html, flags=re.S)
        for blob, figure in cfg["blobs"].items():
            html = html.replace(f"/_blob/{blob}", (FIGURES / figure).as_uri())
        if "/_blob/" in html:
            raise SystemExit(f"Slide {slide_id}: image id not in the {lang} blob map.")
        body.append(html)
    page = cfg["dir"] / "slides_measure.html"                  # intermediate file (git-ignored)
    page.write_text(
        f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8">'
        f"<style>{RESET_CSS}{css}\n{PRINT_CSS}{FONT_CSS}</style></head>"
        f"<body>{''.join(body)}<script>{EXTRACT_JS}</script></body></html>", encoding="utf-8")
    dom = subprocess.run([find_chrome(), "--headless=new", "--disable-gpu", "--allow-file-access-from-files",
                          "--window-size=1920,1080", "--hide-scrollbars", "--virtual-time-budget=5000",
                          "--dump-dom", page.as_uri()],
                         check=True, capture_output=True, text=True).stdout
    page.unlink()
    found = re.search(r'<textarea id="out">([^<]*)</textarea>', dom)
    if not found:
        raise SystemExit("Chrome did not return the slide layout.")
    return json.loads(base64.b64decode(found.group(1)).decode("utf-8")), notes, deck["title"]


def emu(v: float) -> Emu:
    return Emu(int(round(v * EMU_PER_PX)))


def rgb(hex_: str) -> RGBColor:
    return RGBColor.from_string(hex_)


def set_runs(paragraph, runs: list) -> None:
    """Write styled runs (bold, colour, size, link, letter spacing) into one paragraph."""
    for r in runs:
        if r.get("br"):
            paragraph.add_line_break()
            continue
        run = paragraph.add_run()
        run.text = r["t"]
        font = run.font
        font.name, font.size, font.bold, font.italic = FONT, Pt(r["sz"] * 0.5), r["b"], r["i"]
        if r["c"]:
            font.color.rgb = rgb(r["c"])
        if r.get("u"):
            font.underline = True
        if r.get("ls"):
            run._r.get_or_add_rPr().set("spc", str(int(round(r["ls"] * 0.5 * 100))))
        if r.get("href"):
            run.hyperlink.address = r["href"]


def add_text(slide, it: dict) -> None:
    w = it["w"] * WIDTH_SLACK
    x = it["x"] - {"center": (w - it["w"]) / 2, "right": w - it["w"], "end": w - it["w"]}.get(it["align"], 0)
    shape = slide.shapes.add_textbox(emu(x), emu(it["y"]), emu(w), emu(it["h"]))
    tf = shape.text_frame
    tf.word_wrap = not it["nowrap"]
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = ALIGN.get(it["align"], PP_ALIGN.LEFT)
    p.line_spacing = Pt(it["lh"] * 0.5)
    if it.get("bullet"):
        ppr = p._p.get_or_add_pPr()
        ppr.set("marL", str(int(it["bullet"] * EMU_PER_PX)))
        ppr.set("indent", str(-int(it["bullet"] * EMU_PER_PX)))
        if it.get("bulletColor"):
            clr = etree.SubElement(ppr, qn("a:buClr"))
            etree.SubElement(clr, qn("a:srgbClr")).set("val", it["bulletColor"])
        etree.SubElement(ppr, qn("a:buFont")).set("typeface", FONT)
        etree.SubElement(ppr, qn("a:buChar")).set("char", "•")
    set_runs(p, it["runs"])


def add_box(slide, it: dict) -> None:
    if it["w"] < 0.5 or it["h"] < 0.5:
        return
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if it["radius"] > 0 else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(kind, emu(it["x"]), emu(it["y"]), emu(it["w"]), emu(it["h"]))
    if it["radius"] > 0:
        shape.adjustments[0] = min(0.5, it["radius"] / min(it["w"], it["h"]))
    if it["fill"]:
        shape.fill.solid()
        shape.fill.fore_color.rgb = rgb(it["fill"])
    else:
        shape.fill.background()
    if it["line"]:
        shape.line.color.rgb = rgb(it["line"]["c"])
        shape.line.width = emu(it["line"]["w"])
    else:
        shape.line.fill.background()
    shape.shadow.inherit = False
    shape.text_frame.text = ""


def cell_border(cell, side: str, border) -> None:
    """Set one cell edge (lnL/lnR/lnT/lnB): a solid line, or no line."""
    tcPr = cell._tc.get_or_add_tcPr()
    tag = qn(f"a:ln{side}")
    for old in tcPr.findall(tag):
        tcPr.remove(old)
    ln = etree.Element(tag)
    if border and border["w"] > 0 and border["c"]:
        ln.set("w", str(int(border["w"] * EMU_PER_PX)))
        etree.SubElement(etree.SubElement(ln, qn("a:solidFill")), qn("a:srgbClr")).set("val", border["c"])
    else:
        ln.set("w", "0")
        etree.SubElement(ln, qn("a:noFill"))
    # schema order inside tcPr: lnL, lnR, lnT, lnB, ..., fill
    order = ["lnL", "lnR", "lnT", "lnB"]
    after = [c for c in tcPr if c.tag in {qn(f"a:{o}") for o in order[:order.index(f"ln{side}")]}]
    if after:
        after[-1].addnext(ln)
    else:
        tcPr.insert(0, ln)


def add_table(slide, it: dict) -> None:
    rows, cols = len(it["rows"]), max(len(r["cells"]) for r in it["rows"])
    frame = slide.shapes.add_table(rows, cols, emu(it["x"]), emu(it["y"]), emu(it["w"]), emu(it["h"]))
    table = frame.table
    tbl_pr = table._tbl.tblPr
    for attr in ("firstRow", "bandRow"):
        tbl_pr.set(attr, "0")
    style = tbl_pr.find(qn("a:tableStyleId"))
    if style is not None:
        style.text = "{5940675A-B579-460E-94D1-54222C63F5DA}"   # "No Style, Table Grid"; borders set below
    for j, cell in enumerate(it["rows"][0]["cells"]):
        table.columns[j].width = emu(cell["w"])
    for i, row in enumerate(it["rows"]):
        table.rows[i].height = emu(row["h"])
        for j, c in enumerate(row["cells"]):
            cell = table.cell(i, j)
            cell.margin_top, cell.margin_right, cell.margin_bottom, cell.margin_left = (emu(v) for v in c["pad"])
            cell.vertical_anchor = MSO_ANCHOR.BOTTOM if c["valign"] == "bottom" else (
                MSO_ANCHOR.MIDDLE if c["valign"] == "middle" else MSO_ANCHOR.TOP)
            if c["fill"]:
                cell.fill.solid()
                cell.fill.fore_color.rgb = rgb(c["fill"])
            else:
                cell.fill.background()
            p = cell.text_frame.paragraphs[0]
            p.alignment = ALIGN.get(c["align"], PP_ALIGN.LEFT)
            p.line_spacing = Pt(c["lh"] * 0.5)
            set_runs(p, c["runs"])
            for side, b in zip("TRBL", c["borders"]):
                cell_border(cell, side, b)


def add_image(slide, it: dict) -> None:
    path = Path(unquote(urlparse(it["src"]).path))
    pic = slide.shapes.add_picture(str(path), emu(it["x"]), emu(it["y"]), emu(it["w"]), emu(it["h"]))
    pic._element.nvPicPr.cNvPr.set("descr", it["alt"])


def build(lang: str) -> None:
    slides, notes, title = measure(lang)
    prs = Presentation()
    prs.slide_width, prs.slide_height = emu(1920), emu(1080)
    prs.core_properties.title = title
    blank = prs.slide_layouts[6]
    for measured, note in zip(slides, notes):
        slide = prs.slides.add_slide(blank)
        if measured["bg"]:
            slide.background.fill.solid()
            slide.background.fill.fore_color.rgb = rgb(measured["bg"])
        for it in measured["items"]:
            {"text": add_text, "box": add_box, "table": add_table, "image": add_image}[it["type"]](slide, it)
        slide.notes_slide.notes_text_frame.text = note
    prs.save(OUTPUT[lang])
    print(f"Written: {OUTPUT[lang]} ({len(slides)} slides, speaker notes included)")


def main() -> None:
    arg = sys.argv[1] if len(sys.argv) > 1 else "vi"
    for lang in (list(LANGS) if arg == "all" else [arg]):
        if lang not in LANGS:
            raise SystemExit(f"Unknown language '{lang}': use vi, en or all.")
        build(lang)


if __name__ == "__main__":
    main()
