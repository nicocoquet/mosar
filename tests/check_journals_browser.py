"""Recette FR/EN du site compilé, données réelles puis fixture sans réseau externe."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from threading import Thread
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, expect
from check_journals_fixture import TITLES, THEMES_BY_JOURNAL, MOSAR, GENERATED_AT
from journals_pipeline import build_journals_dataset
from mosar_model import PROXIMITY_LEVELS

SITE = Path(__file__).resolve().parents[1] / "site"


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def scenario(browser, origin, lang, fixture):
    context = browser.new_context()
    errors = []
    requests = []
    page = context.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: requests.append(request.url))
    mock = False

    def route_request(route):
        url = route.request.url
        if not url.startswith(origin + "/"):
            route.abort()
        elif mock and urlparse(url).path.endswith("/data/journals-exploration.json"):
            route.fulfill(json=fixture)
        else:
            route.continue_()

    page.route("**/*", route_request)
    url = origin + ("/revues/" if lang == "fr" else "/en/revues/")
    page.goto(url, wait_until="domcontentloaded")
    cards = page.locator("#revues-explorer .rx-card")
    real = json.loads((SITE / "data/journals-exploration.json").read_text(encoding="utf-8"))
    expect(cards).to_have_count(len(real["records"]), timeout=20000)
    mock = True
    page.reload(wait_until="domcontentloaded")
    expect(cards).to_have_count(5, timeout=20000)
    local = cards.filter(has=page.get_by_role("heading", name="Revue sans Mir@bel", exact=True))
    expect(local).to_have_count(1)
    expect(local.locator(".rx-card-visual img").first).to_have_attribute("src", re.compile(r"/default\.jpg$"))
    expect(local.locator(".rx-action").filter(has_text="Mir@bel")).to_have_count(0)
    expect(local.locator(".rx-issn")).to_contain_text("ISSN-E 1234-567X")
    expect(local).to_contain_text("enrichissement Mir@bel non disponible" if lang == "fr" else "Mir@bel enrichment unavailable")
    expect(local.locator("a[href='https://example.org/local']")).to_have_count(1)
    assert not any(url.endswith("/null.jpg") for url in requests)

    search = page.locator(".rx-search")
    search.fill("Revue sans Mir@bel")
    expect(cards).to_have_count(1)
    page.locator(".rx-reset").click()
    expect(cards).to_have_count(5)

    perimeter = page.locator('details[data-facet="perimetre"]')
    perimeter.locator("summary").click()
    perimeter.locator('input[value="Université Paris 1 Panthéon-Sorbonne"]').check()
    expect(cards).to_have_count(1)
    expect(local).to_have_count(1)
    page.locator(".rx-reset").click()

    indexing = page.locator('details[data-facet="indexing"]')
    indexing.locator("summary").click()
    indexing.locator('button[data-binary="ROAD"][data-value="no"]').click()
    expect(cards).to_have_count(2)
    expect(local).to_have_count(0)  # Inconnu n'est pas non.
    indexing.locator('button[data-binary="ROAD"][data-value="all"]').click()
    indexing.locator('button[data-binary="DOAJ"][data-value="no"]').click()
    expect(local).to_have_count(1)  # Non explicite du XLSX.
    page.locator(".rx-reset").click()
    expect(cards).to_have_count(5)
    fmt = page.locator('details[data-facet="format"]')
    fmt.locator("summary").click()
    fmt.locator('button[data-binary="ISSN-E"][data-value="yes"]').click()
    expect(local).to_have_count(1)
    page.locator(".rx-reset").click()
    fmt.locator('button[data-binary="ISSN"][data-value="no"]').click()
    expect(local).to_have_count(0)
    assert not errors, errors
    context.close()
    print(f"Revues {lang}: OK ({len(real['records'])} fiches réelles, fixture de 5 fiches, recherche, périmètre, ISSN et indexation)")


if __name__ == "__main__":
    records, report = build_journals_dataset(
        TITLES, THEMES_BY_JOURNAL, MOSAR, cluster_id=15,
        mosar_source="Fixture Mosar", generated_at=GENERATED_AT,
    )
    fixture = {"records": records, "meta": report, "model": {"proximity_levels": list(PROXIMITY_LEVELS)}}
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=SITE))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            for lang in ("fr", "en"):
                scenario(browser, f"http://127.0.0.1:{server.server_port}", lang, fixture)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
    print("Recette Chromium Revues : FR/EN validées.")
