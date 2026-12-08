"""Recette Chromium de l'administration compilée, sans accès à GitHub/Render.

Les réponses HTTP sont interceptées ; aucun classeur réel, jeton réel,
appel OAuth ou changement de données n'est utilisé.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import mimetypes
from pathlib import Path
from threading import Thread
from urllib.parse import urlparse
from zipfile import ZipFile

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
API = "https://mosar-auth.onrender.com"
RUN_ID = "48129176863"
WORKFLOW = f"https://github.com/nicocoquet/mosar/actions/runs/{RUN_ID}"
ARCHIVE_PATH = f"/mosar/downloads/Mosar-statistiques-{RUN_ID}.zip"
ZIP = BytesIO()
with ZipFile(ZIP, "w") as archive:
    archive.writestr("fr/fixture.csv", "test\n")
ZIP_BYTES = ZIP.getvalue()


def scenario(browser, lang, mode):
    state = {"ready": mode != "delayed", "heads": 0, "gets": 0, "jobs": 0}
    errors = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_HEAD(self):
            self.serve_resource(head=True)

        def do_GET(self):
            self.serve_resource(head=False)

        def serve_resource(self, head):
            path = urlparse(self.path).path
            if path == ARCHIVE_PATH:
                if head:
                    state["heads"] += 1
                else:
                    state["gets"] += 1
                if not state["ready"]:
                    code, mime, body = 404, "text/html", b"Not found"
                elif mode == "wrong-type":
                    code, mime, body = 200, "text/html", b"Not a ZIP"
                else:
                    code, mime, body = 200, "application/zip", ZIP_BYTES
            elif path.startswith("/mosar/"):
                relative = path.removeprefix("/mosar/")
                if relative.endswith("/"):
                    relative += "index.html"
                target = SITE / relative
                if target.is_file() and target.resolve().is_relative_to(SITE.resolve()):
                    code, mime, body = 200, mimetypes.guess_type(target.name)[0] or "application/octet-stream", target.read_bytes()
                    if relative in ("admin/index.html", "en/admin/index.html"):
                        # Seule l'origine de publication est adaptée au serveur de recette.
                        original = b'data-site-url="https://nicocoquet.github.io/mosar/"'
                        assert body.count(original) == 1
                        body = body.replace(original, f'data-site-url="{base}"'.encode())
                else:
                    code, mime, body = 404, "text/plain", b"Not found"
            else:
                code, mime, body = 404, "text/plain", b"Not found"
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if not head:
                self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    origin = f"http://127.0.0.1:{server.server_port}"
    base = origin + "/mosar/"
    archive_url = origin + ARCHIVE_PATH
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    context = browser.new_context(accept_downloads=True)
    # Accélération du seul intervalle de suivi ; aucune modification du JS source.
    context.add_init_script("""(() => {
        const original = window.setTimeout.bind(window);
        window.setTimeout = (fn, delay, ...args) =>
            original(fn, delay === 8000 ? 100 : delay, ...args);
    })()""")
    page = context.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    cors = {"access-control-allow-origin": origin,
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
                           "site_url": base}
            else:
                raise AssertionError(f"Unexpected API path: {url.path}")
            route.fulfill(status=200, headers=cors, content_type="application/json",
                          body=json.dumps(payload))
            return
        if request.url.startswith(origin + "/"):
            # Vrai échange HTTP local, notamment pour le téléchargement Chromium.
            route.continue_()
            return
        # Aucun accès réseau réel, y compris les ressources externes.
        route.abort()

    context.route("**/*", route_request)
    prefix = "en/" if lang == "en" else ""
    page.goto(base + prefix + "admin/#session=fixture-session", wait_until="domcontentloaded")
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
        expect(link).to_have_attribute("href", archive_url)
        expect(link).to_have_attribute("download", "Mosar-statistiques.zip")
        expect(status).to_be_hidden()
        with page.expect_download() as info:
            link.click()
        downloaded = info.value
        assert downloaded.suggested_filename == "Mosar-statistiques.zip"
        actual = downloaded.path().read_bytes()
        assert actual == ZIP_BYTES, f"ZIP reçu : {len(actual)} octets, attendu : {len(ZIP_BYTES)}"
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
    server.shutdown()
    server.server_close()
    thread.join()


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for lang in ("fr", "en"):
            for mode in ("ready", "delayed", "wrong-type", "invalid", "failed"):
                scenario(browser, lang, mode)
        browser.close()
    print("Recette Admin : 10 scénarios FR/EN validés, sans réseau externe.")
