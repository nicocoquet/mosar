from config import load_config, project_path
from statistics_scopes import current_scope


CONFIG = load_config()
STATISTICS_PUBLICATION = CONFIG["publication"]["statistics"]
STATISTICS_PAGES = STATISTICS_PUBLICATION["pages"]

OUTPUTS = {
    lang: project_path(page["output"])
    for lang, page in STATISTICS_PAGES.items()
}

INTRO_FILES = {
    lang: project_path(page["intro"])
    for lang, page in STATISTICS_PAGES.items()
}

DOWNLOADS = project_path(STATISTICS_PUBLICATION["downloads"])

def outputs_for_scope():
    scope = current_scope()
    if scope is None:
        return OUTPUTS
    return {lang: path.parent / "statistiques" / (f"{scope}.md" if lang == "fr" else f"{scope}.en.md")
            for lang, path in OUTPUTS.items()}


def downloads_for(lang):
    """Répertoire isolé par périmètre et langue ; chemins généraux inchangés."""
    scope = current_scope()
    root = DOWNLOADS / scope if scope else DOWNLOADS
    if lang == "fr":
        return root
    if lang == "en":
        return root / "en"
    raise ValueError(f"Langue non prise en charge : {lang}")


def download_prefix(lang):
    scope = current_scope()
    if lang not in ("fr", "en"):
        raise ValueError(f"Langue non prise en charge : {lang}")
    depth = 1 + (lang == "en") + (scope is not None)
    return "../" * depth + "downloads/" + (scope + "/" if scope else "") + ("en/" if lang == "en" else "")

def archive_downloads(run_id):
    """Archive exactly the exports linked from the freshly generated pages."""
    import re
    from zipfile import ZipFile, ZIP_DEFLATED

    if not re.fullmatch(r"[0-9]+", run_id):
        raise ValueError("Invalid workflow run ID")
    entries = {}
    for lang, page in OUTPUTS.items():
        prefix = "../downloads/" if lang == "fr" else "../../downloads/en/"
        pattern = r'href="' + re.escape(prefix) + r'([a-z0-9-]+\.(?:csv|xlsx|jpg|svg))"'
        names = set(re.findall(pattern, page.read_text(encoding="utf-8")))
        if not names:
            raise ValueError(f"No statistical downloads for {lang}")
        for name in sorted(names):
            source = downloads_for(lang) / name
            if not source.is_file() or not source.stat().st_size:
                raise ValueError(f"Missing or empty export: {source}")
            entries[f"{lang}/{name}"] = source
    target = DOWNLOADS / f"Mosar-statistiques-{run_id}.zip"
    # Remove previous build archives, never the individual downloads.
    for old in DOWNLOADS.glob("Mosar-statistiques-*.zip"):
        old.unlink()
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        for name, source in sorted(entries.items()):
            archive.write(source, name)
    with ZipFile(target) as archive:
        if set(archive.namelist()) != set(entries) or archive.testzip() is not None:
            raise ValueError("Invalid statistics archive")
        for name, source in entries.items():
            if archive.read(name) != source.read_bytes():
                raise ValueError(f"Archive content mismatch: {name}")
    print(f"Statistics archive: {target} ({len(entries)} files)")
