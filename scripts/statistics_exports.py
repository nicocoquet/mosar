"""Exports éditoriaux autonomes à partir des graphiques web existants.

Aucune modification des pages ni des fichiers de données. Le dessin SVG
source est vérifié contre l'export brut historique avant composition.
Les résultats sont préparés dans un répertoire temporaire, puis substitués
aux seuls SVG/JPEG publiés après validation de l'ensemble des graphiques.
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from PIL import Image
from playwright.sync_api import sync_playwright

from mosar_dashboard import CHART_ORDER, TITLES
from statistics_export_pilot import WIDTH, NS, compose, credit, extract_card
from statistics_publication import outputs_for_scope, downloads_for, download_prefix
from statistics_scopes import current_scope, INSTITUTIONS

CHARTS = tuple(
    item
    for card in CHART_ORDER
    for item in (("secteurs-revues", card) if card == "disciplines-revues" else (card,))
)
TREEMAPS = {"periodicite-revues", "disciplines-revues"}
LEGEND_REQUIRED = {
    "proximite-revues", "acces-ouvert-rattachement", "format-publication",
    "acces-format-publication", "acces-diffuseur-numerique", "annee-creation",
    "acces-date-creation", "acces-periodicite", "secteurs-revues",
    "acces-discipline", "acces-structure-editoriale", "droits-reutilisation",
}


def digest(data):
    return sha256(data).hexdigest()


def expected_downloads(content, lang):
    prefix = download_prefix(lang)
    return set(re.findall(r'href="' + re.escape(prefix) + r'([a-z0-9-]+\.(?:csv|xlsx|jpg|svg))"', content))


def raw_root(raw):
    return ET.fromstring(raw.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1))


def static_treemap_legend(raw, lang):
    """Les petites cases sans texte restent identifiables dans un fichier statique.

    Les noms, couleurs, effectifs et pourcentages sont lus exclusivement
    dans les primitives existantes (pas de nouveau calcul statistique).
    """
    entries = []
    for group in raw_root(raw).iter(f"{NS}g"):
        if "data-tooltip-label" not in group.attrib:
            continue
        rect = group.find(f"{NS}rect")
        if rect is None:
            raise ValueError("Rectangle de treemap absent")
        label = group.attrib["data-tooltip-label"]
        count = group.attrib["data-tooltip-count"]
        pct = group.attrib["data-tooltip-percent"]
        suffix = f"{pct} %" if lang == "fr" else f"{pct}%"
        entries.append({"text": f"{label} — {count} ({suffix})",
                        "color": rect.attrib["fill"], "dash": False})
    return entries


def publish_exports(report_path=None):
    if len(CHARTS) != len(set(CHARTS)):
        raise ValueError("Identifiants graphiques non uniques")
    outputs = outputs_for_scope()
    originals = {lang: path.read_bytes() for lang, path in outputs.items()}
    tabular = {}
    report = []
    staged = []
    with TemporaryDirectory(prefix="mosar-exports-") as directory:
        root = Path(directory)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": WIDTH, "height": 800}, device_scale_factor=3)
            for lang, initial in originals.items():
                content = initial.decode("utf-8")
                links = expected_downloads(content, lang)
                graphic_links = {name for name in links if name.endswith((".svg", ".jpg"))}
                expected = {f"{chart}.{ext}" for chart in CHARTS for ext in ("svg", "jpg")}
                if graphic_links != expected:
                    raise ValueError(f"Liens graphiques incohérents ({lang}): {graphic_links ^ expected}")
                destination = downloads_for(lang)
                for name in links - graphic_links:
                    path = destination / name
                    tabular[path] = digest(path.read_bytes())
                folder = root / lang
                folder.mkdir()
                for chart_id in CHARTS:
                    raw, metadata = extract_card(page, content, chart_id)
                    original = raw_root(raw)
                    legacy = ET.parse(destination / f"{chart_id}.svg").getroot()
                    if ET.tostring(original) != ET.tostring(legacy):
                        raise AssertionError(f"Le SVG brut ne correspond pas au dessin web : {lang}/{chart_id}")
                    if metadata["credits"] != [credit(lang)]:
                        raise AssertionError(f"Crédit web absent ou incohérent : {lang}/{chart_id}")
                    if chart_id in LEGEND_REQUIRED and not metadata["legends"]:
                        raise ValueError(f"Légende web absente : {lang}/{chart_id}")
                    if chart_id == "proximite-revues" and len(metadata["definitions"]) != 4:
                        raise ValueError("Les quatre définitions doivent être conservées")
                    if chart_id == "acces-ouvert-rattachement" and sum(e["dash"] for e in metadata["legends"]) != 1:
                        raise ValueError("Légende de la ligne de référence absente")
                    if chart_id in TREEMAPS:
                        if metadata["legends"]:
                            raise ValueError("Légende HTML de treemap inattendue")
                        metadata["legends"] = static_treemap_legend(raw, lang)
                    title = original.attrib["aria-label"] if chart_id == "secteurs-revues" else TITLES[chart_id][lang]
                    if current_scope():
                        title += " — " + INSTITUTIONS[current_scope()]
                    svg, height = compose(page, raw, metadata, title, lang, chart_id)
                    target = folder / f"{chart_id}.svg"
                    target.write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + svg, encoding="utf-8")
                    jpg = folder / f"{chart_id}.jpg"
                    page.set_viewport_size({"width": WIDTH, "height": height})
                    page.goto(target.resolve().as_uri())
                    page.locator("svg").first.screenshot(path=str(jpg), type="jpeg", quality=95, animations="disabled")
                    with Image.open(jpg) as image:
                        image.load()
                        if image.size != (WIDTH*3, height*3) or image.mode != "RGB":
                            raise AssertionError(f"JPEG non conforme : {lang}/{chart_id}")
                    for source in (target, jpg):
                        staged.append((source, destination / source.name))
                    report.append({
                        "lang": lang, "chart": chart_id, "width_px": WIDTH*3,
                        "height_px": height*3, "drawing_parity": True,
                        "drawing_sha256": digest(raw.encode()), "page_sha256": digest(initial),
                        "legend_entries": metadata["legends"], "notes": metadata["notes"],
                        "definitions": metadata["definitions"], "credit": credit(lang),
                        "svg_sha256": digest(target.read_bytes()), "jpg_sha256": digest(jpg.read_bytes()),
                    })
                print(f"Exports {lang} : {len(CHARTS)} dessins contrôlés")
            browser.close()
        if len(report) != len(CHARTS)*len(outputs):
            raise AssertionError("Export incomplet")
        for lang, initial in originals.items():
            if outputs[lang].read_bytes() != initial:
                raise AssertionError(f"Page modifiée : {lang}")
        for path, checksum in tabular.items():
            if digest(path.read_bytes()) != checksum:
                raise AssertionError(f"Données modifiées : {path}")
        # Aucun fichier graphique final n'est remplacé avant réussite des contrôles.
        for source, target in staged:
            target.write_bytes(source.read_bytes())
        for lang, initial in originals.items():
            if outputs[lang].read_bytes() != initial:
                raise AssertionError(f"Page modifiée : {lang}")
        for path, checksum in tabular.items():
            if digest(path.read_bytes()) != checksum:
                raise AssertionError(f"Données modifiées : {path}")
    if report_path is not None:
        report_path = Path(report_path)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(f"Exports autonomes : {len(report)} SVG et {len(report)} JPEG ; pages et données intactes.")
