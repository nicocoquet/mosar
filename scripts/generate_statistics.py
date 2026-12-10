from statistics_build import build
from statistics_data import derive, read_rows
from statistics_project import DEFAULT_SOURCE
from statistics_publication import DOWNLOADS, OUTPUTS, archive_downloads, outputs_for_scope, downloads_for
from statistics_scopes import INSTITUTIONS, publication_scope, select_rows
from hashlib import sha256
import argparse
import os


def generate(data, scope=None, legacy_exports=False):
    with publication_scope(scope):
        for lang, path in outputs_for_scope().items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(build(data, lang), encoding="utf-8")
        if not legacy_exports:
            from statistics_exports import publish_exports
            suffix = f"-{scope}" if scope else ""
            publish_exports(report_path=f"generated/statistics-exports-report{suffix}.json")
    opened = sum(v["open"] for v in data["level_access"].values())
    print(f"Corpus{(' ' + scope) if scope else ''} : {data['total']} | accès ouvert={opened} | droits={dict(data['rights'])}")


def general_snapshot():
    files = list(OUTPUTS.values())
    for lang in OUTPUTS:
        files.extend(p for p in downloads_for(lang).iterdir() if p.is_file())
    return {p: sha256(p.read_bytes()).hexdigest() for p in files}


def main(legacy_exports=False):
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    rows = read_rows(DEFAULT_SOURCE)
    generate(derive(rows, DEFAULT_SOURCE), legacy_exports=legacy_exports)

    # Le pilote historique et l'archive Admin conservent leur périmètre général.
    if not legacy_exports:
        before = general_snapshot()
        for scope in INSTITUTIONS:
            selected = select_rows(rows, DEFAULT_SOURCE, scope)
            generate(derive(selected, DEFAULT_SOURCE), scope=scope)
        if general_snapshot() != before:
            raise AssertionError("Les exports institutionnels ont modifié les fichiers généraux")
        print("Isolation des pages et exports généraux : OK")

    if os.environ.get("GITHUB_RUN_ID"):
        archive_downloads(os.environ["GITHUB_RUN_ID"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--legacy-exports", action="store_true", help="Exports historiques du corpus général pour comparaison de recette uniquement")
    main(legacy_exports=parser.parse_args().legacy_exports)
