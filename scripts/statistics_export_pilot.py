"""Recette pilote des exports autonomes, sans modification de la page web.

Le dessin est repris à l'identique depuis le SVG intégré au HTML généré.
Le navigateur mesure les textes et rastérise le SVG final, sans redessiner
les données. Les fichiers de recette sont distincts des exports publiés.
"""
import argparse
import hashlib
import html
import json
from pathlib import Path
import re
import shutil
import xml.etree.ElementTree as ET

from PIL import Image
from playwright.sync_api import sync_playwright

from mosar_dashboard import TITLES
from statistics_publication import OUTPUTS, downloads_for

PILOTS = ("proximite-revues", "acces-diffuseur-numerique", "annee-creation")
NS = "{http://www.w3.org/2000/svg}"
WIDTH = 1000
MARGIN = 20
INK = "#08264a"


def escape(value):
    return html.escape(str(value), quote=True)


def credit(lang):
    return ("Données et DAO : Ibtissam Qaddi (MSH Mondes)." if lang == "fr"
            else "Data and computer-aided drawing: Ibtissam Qaddi (MSH Mondes).")


def extract_card(page, content, chart_id):
    # Le sous-graphique des secteurs est la première représentation de
    # la carte Disciplines ; le treemap disciplinaire est la seconde.
    card_id = "disciplines-revues" if chart_id == "secteurs-revues" else chart_id
    start = f"<!-- CHART:{card_id}:START -->"
    end = f"<!-- CHART:{card_id}:END -->"
    if content.count(start) != 1 or content.count(end) != 1:
        raise ValueError(f"Carte graphique non unique : {card_id}")
    fragment = content.split(start, 1)[1].split(end, 1)[0]
    matches = re.findall(r'<div class="chart-shell">\s*(<svg\b[^>]*>.*?</svg>)', fragment, re.S)
    expected = 2 if card_id == "disciplines-revues" else 1
    if len(matches) != expected:
        raise ValueError(f"Nombre de dessins inattendu : {card_id}, {len(matches)}")
    raw = matches[-1] if chart_id == "disciplines-revues" else matches[0]
    page.goto("about:blank")
    page.set_content(fragment)
    metadata = page.evaluate("""chartId => {
        const card = document.querySelector('.statistics-card');
        const root = chartId === 'secteurs-revues' ? card.querySelector('.statistics-subchart') : card;
        if (!root) throw new Error('Carte graphique absente');
        const owned = selector => Array.from(root.querySelectorAll(selector)).filter(el =>
            chartId !== 'disciplines-revues' || !el.closest('.statistics-subchart'));
        return {
            legends: owned('.chart-legend-item').map(el => {
                const swatch = el.querySelector('.chart-legend-swatch');
                const dash = el.querySelector('.chart-legend-dash');
                if (!swatch && !dash) throw new Error('Symbole de légende inconnu');
                return {text: el.textContent.trim(), color: swatch ? swatch.style.backgroundColor : '#b74f17', dash: !!dash};
            }),
            notes: owned('.statistics-method-note').map(el => el.textContent.trim()),
            definitions: owned('.level-legend .legend-item p').map(el => el.textContent.trim()),
            credits: owned('.statistics-credit').map(el => el.textContent.trim())
        };
    }""", chart_id)
    return raw, metadata


def compose(page, raw, metadata, title, lang, chart_id):
    root = ET.fromstring(raw)
    x0, y0, source_w, source_h = map(float, root.attrib["viewBox"].split())
    if x0 != 0 or y0 != 0 or source_w <= 0 or source_h <= 0:
        raise ValueError("viewBox inattendue")
    drawing = raw[raw.index(">") + 1:raw.rindex("</svg>")]
    parts = []
    def wrap(value, width, size, bold=False):
        return page.evaluate("""({value, width, size, bold}) => {
            const ctx = document.createElement('canvas').getContext('2d');
            ctx.font = (bold ? '700 ' : '400 ') + size + 'px Arial';
            const lines = [];
            let line = '';
            for (const word of value.split(/\\s+/)) {
                const candidate = line ? line + ' ' + word : word;
                if (line && ctx.measureText(candidate).width > width) {
                    lines.push(line);
                    line = word;
                } else line = candidate;
                if (ctx.measureText(line).width > width) throw new Error('Texte trop long : ' + line);
            }
            if (line) lines.push(line);
            return lines;
        }""", dict(value=value, width=width, size=size, bold=bold))

    def text(value, x, y, width, size=16, bold=False):
        lines = wrap(value, width, size, bold)
        step = round(size * 1.35)
        for i, line in enumerate(lines):
            parts.append(f'<text x="{x}" y="{y+i*step}" font-family="Arial, sans-serif" font-size="{size}" font-weight="{700 if bold else 400}" fill="{INK}">{escape(line)}</text>')
        return y + len(lines)*step

    y = text(title, MARGIN, 34, WIDTH-2*MARGIN, 23, True) + 10
    for entry in metadata["legends"]:
        if not entry["text"] or not entry["color"]:
            raise ValueError("Légende incomplète")
        if entry["dash"]:
            parts.append(f'<line x1="{MARGIN}" x2="{MARGIN+18}" y1="{y-5}" y2="{y-5}" stroke="{escape(entry["color"])}" stroke-width="2" stroke-dasharray="7 5"/>')
        else:
            parts.append(f'<rect x="{MARGIN}" y="{y-12}" width="15" height="15" fill="{escape(entry["color"])}"/>')
        y = text(entry["text"], MARGIN+24, y, WIDTH-2*MARGIN-24) + 3
    for note in metadata["notes"]:
        y = text(note, MARGIN, y+5, WIDTH-2*MARGIN, 15) + 4
    y += 12
    definitions = metadata["definitions"]
    graph_w = 540 if definitions else WIDTH-2*MARGIN
    scale = graph_w/source_w
    graph_h = source_h*scale
    # Le contenu original du dessin est copié octet pour octet.
    parts.append(f'<g id="mosar-source-drawing" transform="translate({MARGIN} {y}) scale({scale:.12g})">{drawing}</g>')
    lower = y + graph_h
    if definitions:
        definition_y = y + 22
        for definition in definitions:
            definition_y = text(definition, MARGIN+graph_w+20, definition_y, WIDTH-2*MARGIN-graph_w-20, 15) + 15
        lower = max(lower, definition_y)
    y = int(lower + 24)
    parts.append(f'<text x="{WIDTH-MARGIN}" y="{y}" text-anchor="end" font-family="Arial, sans-serif" font-size="14" fill="{INK}">{escape(credit(lang))}</text>')
    height = y+20
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img">'
           f'<title>{escape(title)}</title><rect width="{WIDTH}" height="{height}" fill="white"/>'
           + "".join(parts) + "</svg>")
    # Vérifier la parité structurelle de chaque primitive graphique.
    parsed = ET.fromstring(svg)
    original = ET.fromstring(raw.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1))
    copied = parsed.find(f"{NS}g[@id='mosar-source-drawing']")
    if copied is None or [ET.tostring(child) for child in copied] != [ET.tostring(child) for child in original]:
        raise AssertionError(f"Le dessin a changé : {chart_id}")
    return svg, height


def run(destination):
    destination.mkdir(parents=True, exist_ok=True)
    report = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": WIDTH, "height": 800}, device_scale_factor=3)
        for lang, path in OUTPUTS.items():
            initial = path.read_bytes()
            content = initial.decode("utf-8")
            for chart_id in PILOTS:
                raw, metadata = extract_card(page, content, chart_id)
                if not metadata["legends"]:
                    raise ValueError(f"Légende pilote absente : {chart_id}")
                if chart_id == "proximite-revues" and len(metadata["definitions"]) != 4:
                    raise ValueError("Définitions des quatre niveaux absentes")
                if chart_id != "proximite-revues" and not metadata["notes"]:
                    raise ValueError(f"Note méthodologique absente : {chart_id}")
                svg, height = compose(page, raw, metadata, TITLES[chart_id][lang], lang, chart_id)
                before = destination / "avant" / lang
                after = destination / "apres" / lang
                before.mkdir(parents=True, exist_ok=True)
                after.mkdir(parents=True, exist_ok=True)
                for ext in ("svg", "jpg"):
                    shutil.copy2(downloads_for(lang) / f"{chart_id}.{ext}", before)
                target = after / f"{chart_id}.svg"
                target.write_text('<?xml version="1.0" encoding="UTF-8"?>\n'+svg, encoding="utf-8")
                page.set_viewport_size({"width": WIDTH, "height": height})
                page.goto(target.resolve().as_uri())
                page.locator("svg").first.screenshot(path=str(after / f"{chart_id}.jpg"), type="jpeg", quality=95, animations="disabled")
                with Image.open(after / f"{chart_id}.jpg") as image:
                    if image.size != (WIDTH*3, height*3) or image.mode != "RGB":
                        raise AssertionError(f"Dimensions ou mode JPEG inattendus : {image.size}, {image.mode}")
                report.append({"lang": lang, "chart": chart_id, "width_px": WIDTH*3, "height_px": height*3,
                               "legend_entries": metadata["legends"], "notes": metadata["notes"],
                               "definitions": metadata["definitions"], "credit": credit(lang),
                               "drawing_sha256": hashlib.sha256(raw.encode()).hexdigest(),
                               "page_sha256": hashlib.sha256(initial).hexdigest(),
                               "drawing_parity": True})
            if path.read_bytes() != initial:
                raise AssertionError("Page statistique modifiée")
        browser.close()
    (destination / "rapport.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(f"Recette pilote : {len(report)} compositions FR/EN ; dessin identique, JPEG 3000 px, pages intactes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("generated/export-pilot"))
    run(parser.parse_args().output)
