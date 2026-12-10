"""Recette des six pages compilées et de leurs exports, sans réseau externe."""
import csv
from collections import Counter
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import Thread
from urllib.parse import urlparse, unquote

from playwright.sync_api import sync_playwright, expect
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from statistics_data import read_rows
from statistics_project import DEFAULT_SOURCE
from statistics_scopes import INSTITUTIONS, select_rows, publication_scope, current_scope
from statistics_exports import CHARTS
from mosar_dashboard import CHART_ORDER

SITE = ROOT / "site"


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def fixture():
    rows = [{"UPN": 1, "UP1": 0}, {"UPN": 0, "UP1": "1"}, {"UPN": " 1 ", "UP1": 1}, {"UPN": None, "UP1": 0}]
    assert select_rows(rows, DEFAULT_SOURCE, "upn") == [rows[0], rows[2]]
    assert select_rows(rows, DEFAULT_SOURCE, "up1") == [rows[1], rows[2]]
    assert select_rows(rows, DEFAULT_SOURCE, None) == rows
    for invalid in ([{"UP1": 1}], [{"UPN": 0}]):
        try:
            select_rows(invalid, DEFAULT_SOURCE, "upn")
        except ValueError:
            pass
        else:
            raise AssertionError("Périmètre absent/vide accepté")
    with publication_scope("upn"):
        assert current_scope() == "upn"
    assert current_scope() is None


def main():
    fixture()
    rows = read_rows(DEFAULT_SOURCE)
    journals = json.loads((SITE / "data/journals-exploration.json").read_text(encoding="utf-8"))["records"]
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=SITE))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_port}"
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            context = browser.new_context()
            context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin + "/") else route.abort())
            page = context.new_page()
            for scope in (None, *INSTITUTIONS):
                selected = select_rows(rows, DEFAULT_SOURCE, scope)
                ids = {str(r["ID_Mosar"]).strip() for r in selected}
                actual = {r["mosar_id"] for r in journals if scope is None or INSTITUTIONS[scope] in r["mosar"]["perimetre"]}
                assert ids == actual and len(ids) == len(selected), f"Concordance Revues : {scope}"
                levels = Counter(int(r[DEFAULT_SOURCE.columns["proximity"]]) for r in selected)
                access = Counter((int(r[DEFAULT_SOURCE.columns["proximity"]]), str(r[DEFAULT_SOURCE.columns["open_access"]]).strip().casefold()) for r in selected)
                for lang in ("fr", "en"):
                    prefix = "/en" if lang == "en" else ""
                    path = prefix + "/statistiques/" + (scope + "/" if scope else "")
                    response = page.goto(origin + path, wait_until="domcontentloaded")
                    assert response.status == 200
                    expect(page.locator(".statistics-card")).to_have_count(len(CHART_ORDER))
                    assert page.locator(".statistics-card h3").evaluate_all("(nodes) => nodes.map(n => n.id)") == list(CHART_ORDER)
                    expect(page.locator(".statistics-credit")).to_have_count(len(CHARTS))
                    logo = page.locator(".statistics-intro .statistics-institution-logo img")
                    if scope:
                        expect(page.locator("h1.statistics-page-title")).to_contain_text(INSTITUTIONS[scope])
                        expect(page.locator(".statistics-intro")).to_contain_text(str(len(ids)))
                        expect(logo).to_have_count(1)
                        expect(logo).to_have_attribute("alt", INSTITUTIONS[scope])
                        assert logo.evaluate("(img) => img.src") == origin + f"/assets/logos/logo_{scope}.png"
                        page.wait_for_function("() => { const img = document.querySelector('.statistics-institution-logo img'); return img && img.complete && img.naturalWidth > 0; }")
                        intro_text = page.locator(".statistics-intro-institution > p")
                        expect(intro_text).to_have_count(1)
                        page.set_viewport_size({"width": 1280, "height": 900})
                        image_box, text_box = logo.bounding_box(), intro_text.bounding_box()
                        assert image_box["x"] + image_box["width"] <= text_box["x"], (scope, lang, "logo à gauche")
                        assert abs(image_box["y"] + image_box["height"] / 2 - text_box["y"] - text_box["height"] / 2) <= 2, (scope, lang, "centrage vertical")
                        page.set_viewport_size({"width": 390, "height": 844})
                        image_box, text_box = logo.bounding_box(), intro_text.bounding_box()
                        assert image_box["y"] + image_box["height"] <= text_box["y"], (scope, lang, "logo au-dessus")
                        assert image_box["x"] >= 0 and image_box["x"] + image_box["width"] <= 390
                        page.set_viewport_size({"width": 1280, "height": 900})
                    else:
                        expect(logo).to_have_count(0)
                        expect(page.locator(".statistics-intro-institution")).to_have_count(0)
                    expected_folder = "/downloads/" + (scope + "/" if scope else "") + ("en/" if lang == "en" else "")
                    links = page.locator(".chart-download").evaluate_all("(nodes) => nodes.map(n => n.href)")
                    assert len(links) == len(set(links)) == 66
                    for link in links:
                        target = unquote(urlparse(link).path)
                        assert target.startswith(expected_folder), (scope, lang, target)
                        assert (SITE / target.lstrip("/")).is_file(), target
                    folder = SITE / expected_folder.lstrip("/")
                    with (folder / "proximite-revues.csv").open(encoding="utf-8-sig", newline="") as handle:
                        table = list(csv.reader(handle, delimiter=";"))[1:]
                    assert {int(r[0]): int(r[1]) for r in table} == {i: levels[i] for i in range(1, 5)}
                    with (folder / "acces-ouvert-rattachement.csv").open(encoding="utf-8-sig", newline="") as handle:
                        table = list(csv.reader(handle, delimiter=";"))[1:]
                    assert {int(r[0]): (int(r[1]), int(r[2])) for r in table} == {i: (access[i, "oui"], access[i, "non"]) for i in range(1, 5)}
                    workbook = load_workbook(folder / "acces-ouvert-rattachement.xlsx", read_only=True, data_only=True)
                    assert list(workbook.active.values)[1:] == [tuple(map(int, row)) for row in table]
                    workbook.close()
                    expect(page.locator(".md-sidebar--secondary .md-nav--secondary .md-nav__title").first).to_have_text("Liste des graphiques" if lang == "fr" else "List of charts")
                    if scope:
                        for link in page.locator(".md-tabs a").evaluate_all("(nodes) => nodes.map(n => n.href)"):
                            assert not urlparse(link).path.rstrip("/").endswith(("/statistiques/upn", "/statistiques/up1"))
                        other = "en" if lang == "fr" else "fr"
                        expect(page.locator(f".mosar-language-switch a[hreflang='{other}']")).to_have_attribute("href", origin + ("/en" if other == "en" else "") + f"/statistiques/{scope}/")
                    print(f"Statistiques {scope or 'general'}/{lang}: OK ({len(ids)} revues, {len(links)} exports)")
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == "__main__":
    main()
