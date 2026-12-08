from statistics_build import build
from statistics_data import derive, read_rows
from statistics_project import DEFAULT_SOURCE
import argparse
import os
from statistics_publication import DOWNLOADS, OUTPUTS, archive_downloads


def main(legacy_exports=False):
    DOWNLOADS.mkdir(parents=True, exist_ok=True)

    rows = read_rows(DEFAULT_SOURCE)
    data = derive(rows, DEFAULT_SOURCE)

    for lang, path in OUTPUTS.items():
        path.write_text(build(data, lang), encoding="utf-8")

    if not legacy_exports:
        from statistics_exports import publish_exports
        publish_exports(report_path="generated/statistics-exports-report.json")

    # L'archive est construite après le remplacement des exports graphiques.
    if os.environ.get("GITHUB_RUN_ID"):
        archive_downloads(os.environ["GITHUB_RUN_ID"])

    opened = sum(v["open"] for v in data["level_access"].values())
    print(
        f"Corpus : {data['total']} | accès ouvert={opened} | "
        f"droits={dict(data['rights'])}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--legacy-exports", action="store_true", help="Exports historiques pour comparaison de recette uniquement")
    main(legacy_exports=parser.parse_args().legacy_exports)
