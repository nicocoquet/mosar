#!/usr/bin/env python3
"""Contrôles structurels du JSON produit pour l'explorateur Revues."""
from __future__ import annotations

import json
from config import load_config, project_path
from mosar_model import PROXIMITY_LEVELS
from statistics_data import read_rows
from statistics_project import DEFAULT_SOURCE


CONFIG = load_config()
SOURCE = project_path(CONFIG["publication"]["journals"]["data_file"])
REQUIRED_RECORD_KEYS = {
    "mosar_id",
    "mirabel_id",
    "mirabel_status",
    "reference_status",
    "title",
    "sigle",
    "issn",
    "issn_details",
    "languages",
    "publishers",
    "country",
    "periodicity",
    "publication_format",
    "publication_fees",
    "labels",
    "ddh",
    "themes",
    "journal_url",
    "mirabel_url",
    "mosar",
}
REQUIRED_MOSAR_KEYS = {
    "proximity_level",
    "open_access",
    "discipline",
    "editorial_structure",
    "licence",
    "licence_mentioned",
    "issn_print_present",
    "issn_electronic_present",
    "laboratoires",
    "associations",
    "diffuseurs_numeriques",
}


def main():
    payload = json.loads(SOURCE.read_text(encoding="utf-8"))
    assert isinstance(payload.get("meta"), dict), "Bloc meta absent ou invalide"
    model = payload.get("model")
    assert isinstance(model, dict), "Bloc model absent ou invalide"
    assert model.get("proximity_levels") == list(PROXIMITY_LEVELS), (
        "Les niveaux de proximité publiés divergent du modèle Mosar"
    )

    records = payload.get("records")
    assert isinstance(records, list), "Bloc records absent ou invalide"

    ids = []
    previous_key = None
    for index, record in enumerate(records, start=1):
        missing = REQUIRED_RECORD_KEYS - record.keys()
        assert not missing, f"Revue {index}: clés absentes {sorted(missing)}"
        assert isinstance(record["mosar_id"], str) and record["mosar_id"], "ID_Mosar invalide"
        rid = record["mirabel_id"]
        assert rid is None or (type(rid) is int and rid > 0), "Identifiant Mir@bel invalide"
        status = record["mirabel_status"]
        assert status in ("matched", "missing_id", "outside_cluster"), "Statut Mir@bel invalide"
        assert (rid is None) == (status == "missing_id"), "Statut et identifiant incohérents"
        assert bool(record["mirabel_url"]) == (rid is not None), "Lien Mir@bel incohérent"
        assert record["title"], f"Revue {index}: titre vide"
        ids.append(record["mosar_id"])
        assert isinstance(record["issn_details"], list), "Détails ISSN invalides"
        assert all(isinstance(item, dict) and "issn" in item and "support" in item for item in record["issn_details"]), "Structure des supports ISSN invalide"

        mosar = record["mosar"]
        assert isinstance(mosar, dict), "Données Mosar obligatoires"
        if mosar is not None:
            missing_mosar = REQUIRED_MOSAR_KEYS - mosar.keys()
            assert not missing_mosar, (
                f"Revue {record['mirabel_id']}: clés Mosar absentes "
                f"{sorted(missing_mosar)}"
            )

        assert isinstance(record["publishers"], list), "Liste des éditeurs invalide"
        assert isinstance(record["journal_url"], str), "URL du site web invalide"
        if mosar is not None:
            for field in ("laboratoires", "associations", "diffuseurs_numeriques"):
                assert isinstance(mosar[field], list), f"Champ {field} invalide"
        raw_level = ((mosar or {}).get("proximity_level") or "").strip()
        try:
            level = int(raw_level)
            if level not in PROXIMITY_LEVELS:
                level = 99
        except (TypeError, ValueError):
            level = 99
        current_key = (level, record["title"].casefold())
        if previous_key is not None:
            assert previous_key <= current_key, (
                "Ordre des revues invalide autour de "
                f"{record['mirabel_id']} ({record['title']})"
            )
        previous_key = current_key

    assert len(ids) == len(set(ids)), "Identifiants Mosar dupliqués"
    rows = read_rows(DEFAULT_SOURCE)
    expected = {str(row["ID_Mosar"]).strip(): str(row[DEFAULT_SOURCE.columns["journal_name"]]).strip() for row in rows}
    assert len(expected) == len(rows) == len(records), "Corpus Revues / Statistiques divergent"
    assert {record["mosar_id"]: record["title"] for record in records} == expected, "Identités ou titres XLSX divergents"
    meta = payload["meta"]
    assert meta["published_count"] == meta["mosar_ids"] == len(records)
    assert meta["matched_count"] == sum(r["mirabel_status"] == "matched" for r in records)
    assert meta["mosar_without_mirabel_ids"] == sorted(r["mosar_id"] for r in records if r["mirabel_id"] is None)
    print(f"Concordance Revues / Statistiques : OK ({len(records)} ID_Mosar et titres)")

    print(
        "Contrôle structurel Revues : OK "
        f"({len(records)} enregistrements, identifiants uniques)"
    )


if __name__ == "__main__":
    main()
