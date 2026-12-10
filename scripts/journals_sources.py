"""Acquisition des sources de données utilisées par l'explorateur des revues."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class MirabelSource:
    """Configuration d'accès aux données Mir@bel."""

    api: str
    cluster_id: int
    project_name: str
    site_url: str


@dataclass(frozen=True)
class MosarJournalSource:
    """Configuration de la source analytique Mosar."""

    xlsx: Path
    sheet: str
    columns: dict[str, str]
    project_name: str
    fallback_enabled: bool
    fallback: Path


def _api_json(source: MirabelSource, path: str):
    """Interroger un endpoint JSON de l'API Mir@bel."""

    request = Request(
        f"{source.api.rstrip('/')}{path}",
        headers={
            "User-Agent": (
                f"{source.project_name}/1.0 (+{source.site_url})"
            )
        },
    )

    with urlopen(request, timeout=45) as response:
        return json.load(response)


def fetch_mirabel_titles(source: MirabelSource) -> list[dict]:
    """Charger les titres actifs de la grappe Mir@bel."""

    records: list[dict] = []
    offset = 0

    while True:
        query = urlencode(
            {
                "grappeid": source.cluster_id,
                "actif": 1,
                "offset": offset,
            }
        )

        batch = _api_json(source, f"/titres?{query}")

        if not isinstance(batch, list):
            raise RuntimeError("Réponse inattendue de /titres")

        records.extend(batch)

        if len(batch) < 1000:
            return records

        offset += 1000


def fetch_mirabel_themes(source: MirabelSource) -> dict[int, list[str]]:
    """Charger les thèmes Mir@bel et les indexer par identifiant de revue."""

    payload = _api_json(
        source,
        f"/themes/grappe/{source.cluster_id}",
    )

    if not isinstance(payload, list):
        raise RuntimeError("Réponse inattendue de /themes/grappe")

    return {
        int(item["revueid"]): [
            theme.get("nom")
            for theme in item.get("themes", [])
            if theme.get("nom")
        ]
        for item in payload
    }


def mosar_identifier(value) -> str:
    """Identifiant interne opaque, indépendant de Mir@bel."""
    return "" if value is None else str(value).strip()


def mirabel_identifier(value) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    if isinstance(value, bool):
        raise ValueError("Identifiant Mir@bel invalide")
    identifier = int(value)
    if identifier <= 0 or (isinstance(value, float) and value != identifier):
        raise ValueError("Identifiant Mir@bel invalide")
    return identifier


def load_mosar_journals(source: MosarJournalSource) -> tuple[dict[str, dict], str]:
    """Charger le corpus Mosar, y compris les revues non alignées."""
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(source.xlsx, data_only=True, read_only=True)
    except (OSError, ValueError) as exc:
        if not source.fallback_enabled:
            raise RuntimeError("Lecture XLSX impossible et fallback CSV désactivé") from exc
        # Le fallback historique n'est utilisable qu'avec des identifiants Mosar explicites.
        output = {}
        with source.fallback.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if not {"mosar_id", "nom_revue"}.issubset(reader.fieldnames or []):
                raise ValueError("Le fallback CSV doit fournir mosar_id et nom_revue")
            for row in reader:
                identifier = mosar_identifier(row.pop("mosar_id"))
                if not identifier or identifier in output or not row["nom_revue"].strip():
                    raise ValueError("Identité Mosar absente ou dupliquée dans le fallback")
                row["mirabel_id"] = mirabel_identifier(row.get("mirabel_id"))
                output[identifier] = row
        return output, f"CSV de fallback ({source.fallback})"

    try:
        rows = workbook[source.sheet].iter_rows(values_only=True)
        headers = [str(value).strip() if value is not None else "" for value in next(rows)]
        if len(headers) != len(set(headers)):
            raise ValueError("En-têtes XLSX dupliqués")
        positions = {header: index for index, header in enumerate(headers)}
        for required in ("ID_Mosar", source.columns["journal_name"]):
            if required not in positions:
                raise ValueError(f"Colonne obligatoire absente : {required}")
        msh_column = source.columns["msh"]
        if msh_column == "MSH Mondes" and msh_column not in positions and "MSH" in positions:
            msh_column = "MSH"
        fields = {
            "nom_revue": source.columns["journal_name"],
            "sous_titre": source.columns["journal_subtitle"],
            "niveau_rattachement": source.columns["proximity"],
            "acces_ouvert": source.columns["open_access"],
            "discipline": source.columns["discipline"],
            "periodicite": source.columns["periodicity"],
            "format": source.columns["format"],
            "type_editeur": source.columns["publisher_type"],
            "licence": source.columns["licence"],
            "licence_mentioned": source.columns["licence_mentioned"],
            "issn_print": source.columns["issn_print"],
            "issn_electronic": source.columns["issn_electronic"],
            "msh": msh_column,
            "upn": source.columns["upn"],
            "up1": source.columns["up1"],
            "laboratoire": source.columns["laboratory"],
            "association": source.columns["association"],
            "editeur": source.columns["publisher"],
            "diffuseur_numerique": source.columns["digital_distributor"],
            "wikipedia": source.columns["wikipedia"],
            "wikipedia_url": source.columns["wikipedia_url"],
            "site_web": source.columns["website"],
        }
        fields.update({
            "mirabel_id": source.columns["mirabel_id"],
            "acronyme": "Acronyme",
            "ddh": "DDH", "ddh_url": "DDH_URL",
            "doaj": "DOAJ", "doaj_url": "DOAJ_URL",
            "wikidata": "Wikidata", "wikidata_url": "Wikidata_URL",
        })
        output = {}
        for number, row in enumerate(rows, start=2):
            # Même population que statistics_data.read_rows : titre non vide.
            if not mosar_identifier(row[positions[source.columns["journal_name"]]]):
                continue
            identifier = mosar_identifier(row[positions["ID_Mosar"]])
            if not identifier or identifier in output:
                raise ValueError(f"ID_Mosar absent ou dupliqué ligne {number}")
            data = {key: row[positions[column]] if column in positions else None
                    for key, column in fields.items()}
            try:
                data["mirabel_id"] = mirabel_identifier(data["mirabel_id"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Mir@bel_ID invalide ligne {number}") from exc
            output[identifier] = data
        return output, f"XLSX {source.project_name}"
    finally:
        workbook.close()
