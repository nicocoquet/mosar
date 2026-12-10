"""Modèle de données et normalisations de l'explorateur de revues.

Ce module ne connaît ni l'API Mir@bel ni le XLSX : il transforme les
métadonnées déjà chargées en enregistrements publiables par l'explorateur.
"""
from __future__ import annotations
import re
from mosar_model import (
    ALLOWED_STRUCTURES,
    DISCIPLINE_MAP,
    FORMAT_MAP,
    LICENCE_MAP,
    normalize_structure,
)

def normalize_open(value):
    """Harmoniser les valeurs d’accès ouvert issues du recensement Mosar."""
    if value is None:
        return None
    text = str(value).strip().casefold()
    if text == "oui":
        return "Accès ouvert"
    if text == "non":
        return "Accès restreint"
    return str(value).strip()

def normalize_licence_mentioned(value):
    """Conserver uniquement une réponse explicite oui/non du XLSX."""
    text = str(value).strip().casefold() if value is not None else ""
    if text in {"oui", "non"}:
        return text
    return None


def normalize_mosar_category(value, mapping, field, journal_id):
    """Normaliser une catégorie Mosar avec validation stricte."""
    text = str(value).strip() if value is not None else ""

    if not text or text == "?":
        return None

    if text not in mapping:
        raise ValueError(
            f"Revue {journal_id} : "
            f"valeur inconnue pour {field} : {text!r}"
        )

    return mapping[text]


def normalize_editorial_structure(value, journal_id):
    """Normaliser la structure éditoriale selon le référentiel Mosar."""
    text = str(value).strip() if value is not None else ""

    if not text or text == "?":
        return None

    canonical = text.lower()

    if canonical not in ALLOWED_STRUCTURES:
        raise ValueError(
            f"Revue {journal_id} : "
            f"structure éditoriale inconnue : {text!r}"
        )

    return normalize_structure(canonical)

def mosar_publication_format(value):
    """Normaliser le format déclaré dans le XLSX Mosar."""
    text = str(value).strip().casefold() if value is not None else ""
    if not text or text == "?":
        return None
    if text not in FORMAT_MAP:
        raise ValueError(f"Format de publication Mosar inconnu : {value!r}")
    return FORMAT_MAP[text]


def external_links(title):
    """Convertir les liens externes Mir@bel en objets URL/libellé."""
    links = []
    for item in title.get("liensext") or []:
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            links.append({"url": item[0], "label": item[1]})
    return links

def journal_references(links):
    """Extraire les référencements DDH, DOAJ, ROAD et Wikidata."""
    supported = {"ddh": "DDH", "doaj": "DOAJ", "road": "ROAD", "wikidata": "Wikidata"}
    references = {}

    for item in links:
        label = str(item.get("label") or "").strip().casefold()
        url = str(item.get("url") or "").strip()

        if label in supported and url:
            references[supported[label]] = {
                "label": supported[label],
                "url": url,
            }

    return references

def title_label(title):
    """Assembler le préfixe et le titre de revue fournis par Mir@bel."""
    return (
        f"{(title.get('prefixe') or '').strip()} "
        f"{(title.get('titre') or 'Titre sans nom').strip()}"
    ).strip()


def country_value(title):
    """Lire le pays malgré les différentes formes possibles de l’API."""
    value = (
        title.get("pays")
        or title.get("payspublication")
        or title.get("pays_publication")
        or title.get("country")
    )
    if isinstance(value, dict):
        return value.get("nom") or value.get("name") or value.get("libelle")
    if isinstance(value, list):
        values = []
        for item in value:
            if isinstance(item, dict):
                values.append(item.get("nom") or item.get("name") or item.get("libelle"))
            elif item:
                values.append(str(item))
        return ", ".join(item for item in values if item) or None
    return str(value).strip() if value not in (None, "") else None


def normalize_perimetre(mosar_data):
    """Construire les appartenances institutionnelles à partir des indicateurs Mosar."""
    correspondances = (
        ("msh", "MSH Mondes"),
        ("upn", "Université Paris Nanterre"),
        ("up1", "Université Paris 1 Panthéon-Sorbonne"),
    )
    perimetres = [
        libelle
        for champ, libelle in correspondances
        if str(mosar_data.get(champ, "")).strip() == "1"
    ]
    return perimetres if perimetres else ["Non renseigné"]


def normalize_pipe_list(value):
    """Découper les valeurs multiples du recensement, en préservant les libellés."""
    if value is None:
        return []
    values = []
    seen = set()
    for part in str(value).split("|"):
        label = part.strip()
        if label and label != "/" and label not in seen:
            values.append(label)
            seen.add(label)
    return values


def normalize_laboratoires(mosar_data):
    """Extraire les laboratoires séparés par |, sans modifier leurs intitulés."""
    valeur = mosar_data.get("laboratoire")
    if valeur is None:
        return []

    laboratoires = []
    deja_vus = set()
    for fragment in str(valeur).split("|"):
        laboratoire = fragment.strip()
        if not laboratoire or laboratoire == "/" or laboratoire in deja_vus:
            continue
        deja_vus.add(laboratoire)
        laboratoires.append(laboratoire)
    return laboratoires


def explicit_flag(value):
    text = str(value).strip().casefold() if value is not None else ""
    if text in ("oui", "1", "true"):
        return True
    if text in ("non", "0", "false"):
        return False
    return None


def local_issns(value):
    # Ne pas publier des marqueurs de non-renseignement comme des ISSN.
    return list(dict.fromkeys(re.findall(r"(?<![0-9])\d{4}-\d{3}[0-9Xx](?![0-9])", str(value or ""))))


def local_issn_presence(value):
    if local_issns(value):
        return True
    return False if explicit_flag(value) is False else None


def build_record(title, themes, mosar_data, *, mosar_id, mirabel_id):
    """Fusionner les sources sans faire dépendre l'identité de Mir@bel."""
    matched = title is not None
    title = title or {}
    rid = mirabel_id
    status = "matched" if matched else "missing_id" if rid is None else "outside_cluster"
    issn_objects = title.get("issns") or []
    if not matched:
        issn_objects = [
            {"issn": issn, "support": support}
            for field, support in (("issn_print", "papier"), ("issn_electronic", "électronique"))
            for issn in local_issns(mosar_data.get(field))
        ]
    issns = [
        item["issn"]
        for item in issn_objects
        if isinstance(item, dict) and item.get("issn")
    ]
    links = external_links(title)
    references = journal_references(links)
    if mosar_data:
        wiki_url = str(mosar_data.get("wikipedia_url") or "").strip()
        wiki_flag = str(mosar_data.get("wikipedia") or "").strip().casefold()
        if wiki_url.startswith(("https://", "http://")) and wiki_flag not in ("non", "0"):
            references["Wikipédia"] = {"label": "Wikipédia", "url": wiki_url}
        elif wiki_flag in ("oui", "1"):
            references["Wikipédia"] = {"label": "Wikipédia", "url": None}
    ddh = next(
        (
            item
            for item in links
            if str(item["label"]).strip().casefold() == "ddh"
        ),
        None,
    )

    reference_status = {}
    if not matched:
        for name, field in (("DDH", "ddh"), ("DOAJ", "doaj"), ("Wikidata", "wikidata"), ("Wikipédia", "wikipedia")):
            flag = explicit_flag(mosar_data.get(field))
            url = str(mosar_data.get(field + "_url") or "").strip()
            if flag is not False and url.startswith(("https://", "http://")):
                references[name] = {"label": name, "url": url}
                flag = True
            elif flag is True:
                references[name] = {"label": name, "url": None}
            reference_status[name] = flag
        reference_status["ROAD"] = None
        ddh = references.get("DDH") if references.get("DDH", {}).get("url") else None

    labels = [
        str(item).strip()
        for item in (title.get("labellisation") or [])
        if str(item).strip()
    ]

    is_diamond = any(
        label.casefold() == "ddh diamond journal"
        for label in labels
    )

    mirabel_title = title_label(title) if matched else None

    mosar_title = (
        str(mosar_data.get("nom_revue") or "").strip()
        if mosar_data
        else ""
    )

    mosar_subtitle = (
        str(mosar_data.get("sous_titre") or "").strip()
        if mosar_data
        else ""
    )

    return {
        "mosar_id": mosar_id,
        "mirabel_id": rid,
        "mirabel_status": status,
        "reference_status": reference_status,
        "title": mosar_title or mirabel_title,
        "subtitle": mosar_subtitle,
        "mirabel_title": mirabel_title,
        "sigle": (title.get("sigle") or "") if matched else str(mosar_data.get("acronyme") or "").strip(),
        "issn": list(dict.fromkeys(issns)),
        "issn_details": list({(str(item["issn"]), str(item.get("support") or "").strip().casefold()): {"issn": str(item["issn"]), "support": str(item.get("support") or "").strip().casefold()} for item in issn_objects if isinstance(item, dict) and item.get("issn")}.values()),
        "languages": title.get("langues") or [],
        "publishers": normalize_pipe_list(mosar_data.get("editeur")) if mosar_data else [],
        "country": country_value(title),
        "periodicity": str(mosar_data.get("periodicite") or "").strip() or None if mosar_data else None,
        "publication_format": mosar_publication_format(mosar_data.get("format")) if mosar_data else None,
        "publication_fees": title.get("fraispublication")
        or title.get("frais_publication")
        or None,
        "labels": labels,
        "is_diamond": is_diamond if matched else None,
        "references": references,
        "ddh": ddh,
        "themes": themes,
        "journal_url": str(mosar_data.get("site_web") or "").strip() if mosar_data else "",
        "mirabel_url": (title.get("url_revue_mirabel")
        or f"https://reseau-mirabel.info/revue/{rid}") if rid is not None else None,
        "mosar": None
        if not mosar_data
        else {
            "proximity_level": str(
                mosar_data.get("niveau_rattachement") or ""
            ).strip(),
            "open_access": normalize_open(mosar_data.get("acces_ouvert")),
            "discipline": str(mosar_data.get("discipline") or "").strip(),
            "editorial_structure": str(
                mosar_data.get("type_editeur") or ""
            ).strip(),
            "licence": str(mosar_data.get("licence") or "").strip(),
            "licence_mentioned": normalize_licence_mentioned(mosar_data.get("licence_mentioned")),
            "issn_print_present": bool(str(mosar_data.get("issn_print") or "").strip()) if matched else local_issn_presence(mosar_data.get("issn_print")),
            "issn_electronic_present": bool(str(mosar_data.get("issn_electronic") or "").strip()) if matched else local_issn_presence(mosar_data.get("issn_electronic")),
            "perimetre": normalize_perimetre(mosar_data),
            "laboratoires": normalize_laboratoires(mosar_data),
            "associations": normalize_pipe_list(mosar_data.get("association")),
            "diffuseurs_numeriques": normalize_pipe_list(mosar_data.get("diffuseur_numerique")),
            "discipline_normalized": normalize_mosar_category(
                mosar_data.get("discipline"),
                DISCIPLINE_MAP,
                "discipline",
                mosar_id,
            ),
            "editorial_structure_normalized": normalize_editorial_structure(
                mosar_data.get("type_editeur"),
                mosar_id,
            ),
            "licence_normalized": normalize_mosar_category(
                mosar_data.get("licence"),
                LICENCE_MAP,
                "licence",
                mosar_id,
            ),
        },
    }
