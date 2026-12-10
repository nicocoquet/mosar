from datetime import datetime, timezone
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from journals_pipeline import build_journals_dataset


GENERATED_AT = datetime(
    2026,
    10,
    7,
    12,
    0,
    0,
    tzinfo=timezone.utc,
)


TITLES = [
    {
        "revueid": 101,
        "prefixe": "La",
        "titre": "Revue Alpha",
        "sigle": "RA",
        "issns": [
            {"issn": "1111-1111", "support": "papier"},
            {"issn": "2222-2222", "support": "électronique"},
        ],
        "langues": ["Français", "Anglais"],
        "editeurs": ["Éditeur Alpha"],
        "pays": {"nom": "France"},
        "periodicite": "Semestriel",
        "fraispublication": "Non",
        "labellisation": ["DOAJ"],
        "liensext": [
            ["https://example.org/alpha", "Site de la revue"],
            ["https://example.org/alpha-ddh", "DDH"],
            ["https://road.issn.org/issn/1111-1111", "ROAD"],
        ],
        "url": "https://example.org/alpha",
        "url_revue_mirabel": "https://reseau-mirabel.info/revue/101",
    },
    {
        "revueid": 102,
        "titre": "Revue Bêta",
        "issns": [
            {"issn": "3333-3333", "support": "electronique"},
        ],
        "langues": ["Français"],
        "editeurs": ["Éditeur Bêta"],
        "payspublication": "Belgique",
        "periodicite": "Annuel",
        "labellisation": [],
        "liensext": [],
        "url": "https://example.org/beta",
    },
    {
        "revueid": 103,
        "titre": "Revue Gamma",
        "issns": [
            {"issn": "4444-4444", "support": "papier"},
        ],
        "langues": ["Anglais"],
        "editeurs": ["Éditeur Gamma"],
        "country": "Italie",
        "periodicite": "",
        "labellisation": ["ERIH PLUS"],
        "liensext": [],
    },
    {
        "revueid": 104,
        "titre": "Revue Delta",
        "issns": [],
        "langues": [],
        "editeurs": [],
        "pays": [{"nom": "France"}, {"nom": "Suisse"}],
        "labellisation": [],
        "liensext": [],
    },
    # Doublon Mir@bel volontaire : le pipeline doit conserver
    # uniquement la première occurrence du revueid 102.
    {
        "revueid": 102,
        "titre": "Revue Bêta — doublon",
        "issns": [],
    },
]


THEMES_BY_JOURNAL = {
    101: ["Archéologie", "Histoire"],
    102: ["Linguistique"],
    103: ["Anthropologie"],
    104: [],
}


MOSAR = {
    101: {
        "niveau_rattachement": "1",
        "acces_ouvert": "Oui",
        "discipline": "Archéologie",
        "type_editeur": "Éditeur public",
        "format": "papier+numérique",
        "licence": "CC BY",
        "licence_mentioned": "oui",
        "issn_print": "1111-1111",
        "issn_electronic": "",
        "periodicite": "semestriel",
        "editeur": "Éditeur Mosar A | Éditeur Mosar B",
        "association": "Association A | Association B",
        "diffuseur_numerique": "OpenEdition Journals | Cairn.info",
        "site_web": "https://example.org/mosar-alpha",
        "wikipedia": 1,
        "wikipedia_url": "https://fr.wikipedia.org/wiki/Alpha",
    },
    102: {
        "niveau_rattachement": "3",
        "acces_ouvert": "Non",
        "discipline": "Linguistique",
        "type_editeur": "Association",
        "format": "papier",
        "licence": "Tous droits réservés",
        "licence_mentioned": "non",
        "issn_print": "",
        "issn_electronic": "3333-3333",
        "periodicite": "annuel",
        "editeur": "Éditeur Mosar Bêta",
        "site_web": "",
        "wikipedia": 0,
    },
    103: {
        "niveau_rattachement": "2",
        "acces_ouvert": "Oui",
        "discipline": "Anthropologie",
        "type_editeur": "Organisme de recherche public",
        "format": "numérique",
        "licence": "CC BY-NC",
    },
    # Identifiant Mosar volontairement absent de la grappe Mir@bel.
    999: {
        "niveau_rattachement": "4",
        "acces_ouvert": "Non",
        "discipline": "Histoire",
        "type_editeur": "Éditeur privé",
        "licence": "Tous droits réservés",
    },
}


def assert_equal(actual, expected, label):
    if actual != expected:
        raise AssertionError(
            f"{label}\n"
            f"  attendu : {expected!r}\n"
            f"  obtenu  : {actual!r}"
        )


def check_msh_column():
    """Contrôler l'expurgation réelle puis la jointure XLSX et le périmètre."""
    from io import BytesIO
    from tempfile import TemporaryDirectory

    from openpyxl import Workbook, load_workbook
    from config import load_config
    from journals_sources import MosarJournalSource, load_mosar_journals
    from xlsx_preview import prepare_xlsx

    config = load_config()
    columns = config["columns"]
    assert_equal(columns["msh"], "MSH Mondes", "Nouvel en-tête de référence")
    cases = (
        (["MSH Mondes"], [1], ["MSH Mondes", "Université Paris Nanterre"]),
        (["MSH"], [1], ["MSH Mondes", "Université Paris Nanterre"]),
        (["MSH", "MSH Mondes"], [1, 0], ["Université Paris Nanterre"]),
        (["MSH", "MSH Mondes"], [0, 1], ["MSH Mondes", "Université Paris Nanterre"]),
        ([], [], ["Université Paris Nanterre"]),
    )
    with TemporaryDirectory() as directory:
        path = Path(directory) / "recensement.xlsx"
        for msh_headers, msh_values, expected in cases:
            headers = ["ID_Mosar", columns["mirabel_id"], columns["journal_name"],
                       columns["upn"], columns["up1"], *msh_headers, "Contacts"]
            workbook = Workbook()
            workbook.active.title = config["data"]["sheet"]
            workbook.active.append(headers)
            workbook.active.append(["M1", 101, "Revue Alpha", 1, 0, *msh_values, "privé"])
            workbook.active.append(["M2", 102, "Revue Bêta", 0, 1, *([0] * len(msh_headers)), "privé"])
            stream = BytesIO()
            workbook.save(stream)
            workbook.close()
            preview = prepare_xlsx(
                stream.getvalue(),
                sheet=config["data"]["sheet"],
                allowed_columns=set(config["privacy"]["allowed_columns"]),
                forbidden_columns=set(config["privacy"]["forbidden_columns"]),
            )
            assert_equal(preview.report["unknown_columns_removed"], [], "En-têtes MSH autorisés")
            assert_equal(preview.report["private_columns_removed"], ["Contacts"], "Expurgation inchangée")
            path.write_bytes(preview.content)
            with_header = load_workbook(path, read_only=True)
            try:
                assert_equal(list(next(with_header.active.values)), headers[:-1], "Colonnes conservées")
            finally:
                with_header.close()
            data, label = load_mosar_journals(MosarJournalSource(
                xlsx=path, sheet=config["data"]["sheet"], columns=columns,
                project_name="Mosar", fallback_enabled=False,
                fallback=Path(directory) / "unused.csv",
            ))
            records, _ = build_journals_dataset(
                TITLES[:2], THEMES_BY_JOURNAL, data, cluster_id=15,
                mosar_source=label, generated_at=GENERATED_AT,
            )
            by_id = {record["mirabel_id"]: record for record in records}
            assert_equal(by_id[101]["mosar"]["perimetre"], expected, f"Périmètre {msh_headers}")
            assert_equal(by_id[102]["mosar"]["perimetre"], ["Université Paris 1 Panthéon-Sorbonne"], "Autre périmètre inchangé")
    print("Colonnes MSH / MSH Mondes : 5 scénarios XLSX validés.")


def main():
    check_msh_column()
    records, report = build_journals_dataset(
        TITLES,
        THEMES_BY_JOURNAL,
        MOSAR,
        cluster_id=15,
        mosar_source="Fixture Mosar",
        generated_at=GENERATED_AT,
    )

    assert_equal(
        len(records),
        4,
        "Nombre de revues uniques",
    )

    assert_equal(
        [record["mirabel_id"] for record in records],
        [101, 103, 102, 104],
        "Tri des revues par niveau de rattachement Mosar",
    )

    by_id = {
        record["mirabel_id"]: record
        for record in records
    }

    alpha = by_id[101]

    assert_equal(
        alpha["title"],
        "La Revue Alpha",
        "Construction du titre avec préfixe",
    )

    assert_equal(
        alpha["issn_details"],
        [{"issn": "1111-1111", "support": "papier"}, {"issn": "2222-2222", "support": "électronique"}],
        "ISSN et supports Mir@bel conservés",
    )

    assert_equal(
        alpha["publication_format"],
        "Papier et numérique",
        "Format papier et numérique",
    )

    assert_equal(
        alpha["themes"],
        ["Archéologie", "Histoire"],
        "Thèmes Mir@bel",
    )

    assert_equal(
        alpha["country"],
        "France",
        "Pays sous forme d'objet Mir@bel",
    )

    assert_equal(
        alpha["ddh"],
        {
            "url": "https://example.org/alpha-ddh",
            "label": "DDH",
        },
        "Lien DDH",
    )

    assert_equal(
        alpha["mosar"],
        {
            "proximity_level": "1",
            "open_access": "Accès ouvert",
            "discipline": "Archéologie",
            "editorial_structure": "Éditeur public",
            "licence": "CC BY",
            "licence_mentioned": "oui",
            "issn_print_present": True,
            "issn_electronic_present": False,
            "discipline_normalized": "Archéologie",
            "editorial_structure_normalized": "Éditeur public",
            "licence_normalized": "Licence Creative Commons",
            "perimetre": ["Non renseigné"],
            "laboratoires": [],
            "associations": ["Association A", "Association B"],
            "diffuseurs_numeriques": ["OpenEdition Journals", "Cairn.info"],
        },
        "Enrichissement Mosar",
    )

    assert_equal(alpha["publishers"], ["Éditeur Mosar A", "Éditeur Mosar B"], "Éditeurs XLSX multiples")
    assert_equal(alpha["periodicity"], "semestriel", "Périodicité XLSX")
    assert_equal(alpha["journal_url"], "https://example.org/mosar-alpha", "Site web XLSX")
    assert_equal(
        alpha["references"]["ROAD"]["url"],
        "https://road.issn.org/issn/1111-1111",
        "Référencement ROAD issu de Mir@bel",
    )
    assert_equal(alpha["references"]["Wikipédia"]["url"], "https://fr.wikipedia.org/wiki/Alpha", "Référencement Wikipédia")

    # Les données absentes du nouveau XLSX ne doivent pas bloquer la publication.
    from journals_model import normalize_mosar_category, normalize_editorial_structure, normalize_licence_mentioned
    assert_equal(normalize_licence_mentioned(' Oui '), 'oui', 'Licence mentionnée oui')
    assert_equal(normalize_licence_mentioned('NON'), 'non', 'Licence mentionnée non')
    assert_equal(normalize_licence_mentioned(''), None, 'Licence mentionnée absente')
    from mosar_model import DISCIPLINE_MAP, LICENCE_MAP
    assert_equal(
        normalize_mosar_category("?", LICENCE_MAP, "licence", 2127),
        None,
        "Licence non renseignée (?)",
    )
    assert_equal(
        normalize_mosar_category("?", DISCIPLINE_MAP, "discipline", 2127),
        None,
        "Discipline non renseignée (?)",
    )
    assert_equal(
        normalize_editorial_structure("", 2127),
        None,
        "Structure éditoriale absente",
    )
    try:
        normalize_mosar_category("licence inconnue", LICENCE_MAP, "licence", 2127)
    except ValueError:
        pass
    else:
        raise AssertionError("Une licence réellement inconnue doit être rejetée")

    from journals_model import mosar_publication_format
    assert_equal(mosar_publication_format(" papier+numérique "), "Papier et numérique", "Normalisation du format XLSX")
    assert_equal(mosar_publication_format(""), None, "Format XLSX absent")
    try:
        mosar_publication_format("format inattendu")
    except ValueError:
        pass
    else:
        raise AssertionError("Un format XLSX inconnu doit être signalé")

    beta = by_id[102]

    assert_equal(
        beta["title"],
        "Revue Bêta",
        "Conservation de la première occurrence d'un revueid dupliqué",
    )

    assert_equal(beta["issn_details"], [{"issn": "3333-3333", "support": "electronique"}], "ISSN électronique seul")

    assert_equal(
        beta["publication_format"],
        "Papier",
        "Format XLSX papier prioritaire sur ISSN électronique Mir@bel",
    )

    assert_equal(
        beta["country"],
        "Belgique",
        "Pays via payspublication",
    )

    assert_equal(
        beta["mosar"]["open_access"],
        "Accès restreint",
        "Normalisation de l'accès restreint",
    )

    assert_equal(beta["mosar"]["issn_print_present"], False, "ISSN absent du XLSX")
    assert_equal(beta["mosar"]["issn_electronic_present"], True, "ISSN-E présent dans le XLSX")
    assert_equal(beta["mosar"]["licence_mentioned"], "non", "Licence mentionnée négative")
    assert_equal(beta["journal_url"], "", "Absence de repli vers Mir@bel pour le site web")
    assert_equal(beta["publishers"], ["Éditeur Mosar Bêta"], "Éditeur XLSX prioritaire")
    assert_equal("Wikipédia" in beta["references"], False, "Pas de référencement Wikipédia absent")

    gamma = by_id[103]

    assert_equal(
        gamma["publication_format"],
        "Numérique",
        "Format XLSX numérique prioritaire sur ISSN papier Mir@bel",
    )

    assert_equal(
        gamma["periodicity"],
        None,
        "Périodicité vide sans donnée XLSX",
    )

    assert_equal(
        gamma["mirabel_url"],
        "https://reseau-mirabel.info/revue/103",
        "URL Mir@bel par défaut",
    )

    delta = by_id[104]

    assert_equal(
        delta["country"],
        "France, Suisse",
        "Pays multiples",
    )

    assert_equal(
        delta["publication_format"],
        None,
        "Format inconnu",
    )

    assert_equal(
        delta["mosar"],
        None,
        "Revue Mir@bel sans enrichissement Mosar",
    )

    assert_equal(
        report,
        {
            "generated_at": "2026-10-07T12:00:00+00:00",
            "cluster_id": 15,
            "mirabel_active_titles": 5,
            "mirabel_unique_reviews": 4,
            "mosar_source": "Fixture Mosar",
            "mosar_ids": 4,
            "matched_ids": [101, 102, 103],
            "matched_count": 3,
            "mirabel_without_mosar_count": 1,
            "mosar_outside_cluster_ids": [999],
            "duplicate_active_title_review_ids": [102],
        },
        "Rapport de jointure",
    )

    print("Fixture Revues : OK")
    print("5 titres Mir@bel fictifs, 4 revues uniques contrôlées.")
    print("Jointure, dédoublonnage, normalisations et tri conformes.")


if __name__ == "__main__":
    main()