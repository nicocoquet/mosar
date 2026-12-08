"""Recette Chromium de l'administration compilée, sans accès à GitHub/Render.

Les réponses HTTP sont interceptées ; aucun classeur réel, jeton réel,
appel OAuth ou changement de données n'est utilisé.
"""
from io import BytesIO
import json
import mimetypes
from pathlib import Path
from urllib.parse import urlparse
from zipfile import ZipFile

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
ORIGIN = "https://nicocoquet.github.io"
BASE = ORIGIN + "/mosar/"
API = "https://mosar-auth.onrender.com"
RUN_ID = "48129176863"
WORKFLOW = f"https://github.com/nicocoquet/mosar/actions/runs/{RUN_ID}"
ARCHIVE = BASE + f"downloads/Mosar-statistiques-{RUN_ID}.zip"
ZIP = BytesIO()
with ZipFile(ZIP, "w") as archive:
    archive.writestr("fr/fixture.csv", "test\n")
ZIP_BYTES = ZIP.getvalue()


def scenario(browser, lang, mode):
    state = {"ready": mode != "delayed", "heads": 0, "gets": 0, "jobs": 0}
    errors = []
    context = browser.new_context(accept_downloads=True)
    # Accélération du seul intervalle de suivi ; aucune modification du JS source.
    context.add_init_script("""(() => {
        const original = window.setTimeout.bind(window);
        window.setTimeout = (fn, delay, ...args) =>
            original(fn, delay === 8000 ? 100 : delay, ...args);
    })()""")
    page = context.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    cors = {"access-control-allow-origin": ORIGIN,
            "access-control-allow-methods": "GET, POST, OPTIONS",
            "access-control-allow-headers": "authorization, content-type"}

    def route_request(route):
        request = route.request
        url = urlparse(request.url)
        if request.url.startswith(API + "/"):
            if request.method == "OPTIONS":
                route.fulfill(status=204, headers=cors)
                return
            if url.path == "/auth/session":
                payload = {"user": {"login": "nicocoquet"}}
            elif url.path == "/api/preview":
                payload = {"preview_token": "fixture-preview", "report": {
                    "rows_retained": 1, "columns_retained": 2, "rows_without_id_removed": 0,
                    "private_columns_removed": [], "unknown_columns_removed": []}}
            elif url.path == "/api/publish":
                payload = {"job_token": "fixture-job"}
            elif url.path == "/api/jobs/fixture-job":
                state["jobs"] += 1
                status = "failed" if mode == "failed" else "completed"
                payload = {"status": status, "stages": [],
                           "workflow_url": "https://github.com/example" if mode == "invalid" else WORKFLOW,
                           "site_url": BASE}
            else:
                raise AssertionError(f"Unexpected API path: {url.path}")
            route.fulfill(status=200, headers=cors, content_type="application/json",
                          body=json.dumps(payload))
            return
        if request.url == ARCHIVE:
            if request.method == "HEAD":
                state["heads"] += 1
                if not state["ready"]:
                    route.fulfill(status=404, content_type="text/html")
                elif mode == "wrong-type":
                    route.fulfill(status=200, content_type="text/html")
                else:
                    route.fulfill(status=200, content_type="application/zip")
            elif request.method == "GET":
                state["gets"] += 1
                route.fulfill(status=200, content_type="application/zip", body=ZIP_BYTES)
            else:
                raise AssertionError(f"Unexpected archive method: {request.method}")
            return
        if url.netloc == "nicocoquet.github.io" and url.path.startswith("/mosar/"):
            relative = url.path.removeprefix("/mosar/")
            if relative.endswith("/"):
                relative += "index.html"
            target = SITE / relative
            if target.is_file():
                route.fulfill(path=target, content_type=mimetypes.guess_type(target.name)[0] or "application/octet-stream")
            else:
                route.fulfill(status=404)
            return
        # Aucun accès réseau réel, y compris les ressources externes.
        route.abort()

    context.route("**/*", route_request)
    prefix = "en/" if lang == "en" else ""
    page.goto(BASE + prefix + "admin/#session=fixture-session", wait_until="domcontentloaded")
    expect(page.locator("#admin-file")).to_be_enabled()
    page.locator("#admin-file").set_input_files({
        "name": "fixture.xlsx",
        "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "buffer": b"synthetic fixture; preview intercepted",
    })
    page.locator("#admin-preview").click()
    expect(page.locator("#admin-report-panel")).to_be_visible()
    page.locator("#admin-confirm").check()
    page.locator("#admin-publish").click()
    expect(page.locator("#admin-result-panel")).to_be_visible()
    link = page.locator("#admin-statistics-download")
    status = page.locator("#admin-statistics-status")
    if mode == "delayed":
        expect(status).to_be_visible()
        expect(link).to_be_hidden()
        state["ready"] = True
    if mode in ("ready", "delayed"):
        expect(link).to_be_visible()
        expect(link).to_have_attribute("href", ARCHIVE)
        expect(link).to_have_attribute("download", "Mosar-statistiques.zip")
        expect(status).to_be_hidden()
        with page.expect_download() as info:
            link.click()
        downloaded = info.value
        assert downloaded.suggested_filename == "Mosar-statistiques.zip"
        assert downloaded.path().read_bytes() == ZIP_BYTES
        assert state["gets"] == 1
        assert state["heads"] >= (2 if mode == "delayed" else 1)
    elif mode == "wrong-type":
        expect(status).to_be_visible()
        expect(link).to_be_hidden()
        assert state["heads"] >= 1
    elif mode == "invalid":
        expect(status).to_be_visible()
        expect(link).to_be_hidden()
        assert state["heads"] == 0
    elif mode == "failed":
        expect(page.locator("#admin-error-download")).to_be_visible()
        expect(link).to_be_hidden()
        expect(status).to_be_hidden()
        assert state["heads"] == 0
    assert not errors, errors
    print(f"Admin {lang}/{mode}: OK (jobs={state['jobs']}, HEAD={state['heads']}, GET={state['gets']})")
    context.close()


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for lang in ("fr", "en"):
            for mode in ("ready", "delayed", "wrong-type", "invalid", "failed"):
                scenario(browser, lang, mode)
        browser.close()
    print("Recette Admin : 10 scénarios FR/EN validés, sans réseau externe.")
