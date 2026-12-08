from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from statistics_data import StatisticsSource, derive, read_rows


FIXTURE = ROOT / "tests" / "fixtures" / "minimal-corpus.xlsx"

FIXTURE_COLUMNS = {
    "journal_name": "Nom revue",
    "proximity": "Niveau rattachement",
    "open_access": "Accès ouvert",
    "format": "Format",
    "creation_year": "Année de création",
    "periodicity": "Nombre de n°s par an",
    "discipline": "Discipline",
    "publisher_type": "Type d'éditeur",
    "licence": "Licence",
}

FIXTURE_SOURCE = StatisticsSource(
    xlsx=FIXTURE,
    sheet="recensement",
    columns=FIXTURE_COLUMNS,
)


def assert_equal(actual, expected, label):
    if actual != expected:
        raise AssertionError(
            f"{label}\n"
            f"  attendu : {expected!r}\n"
            f"  obtenu  : {actual!r}"
        )


def nested_dict(value):
    return {key: dict(counter) for key, counter in value.items()}


def main():
    rows = read_rows(FIXTURE_SOURCE)
    data = derive(rows, FIXTURE_SOURCE)

    assert_equal(
        data["total"],
        12,
        "Nombre total de revues",
    )

    assert_equal(
        dict(data["levels"]),
        {1: 3, 2: 3, 3: 3, 4: 3},
        "Niveaux de rattachement",
    )

    assert_equal(
        nested_dict(data["level_access"]),
        {
            1: {"open": 2, "restricted": 1},
            2: {"restricted": 2, "open": 1},
            3: {"open": 2, "restricted": 1},
            4: {"restricted": 2, "open": 1},
        },
        "Accès ouvert par niveau de rattachement",
    )

    assert_equal(
        dict(data["formats"]),
        {
            "Numérique": 4,
            "Papier": 3,
            "Papier et numérique": 5,
        },
        "Formats",
    )

    assert_equal(
        nested_dict(data["format_access"]),
        {
            "Numérique": {"open": 2, "restricted": 2},
            "Papier": {"restricted": 2, "open": 1},
            "Papier et numérique": {"open": 3, "restricted": 2},
        },
        "Accès ouvert par format",
    )

    assert_equal(
        sum(data["years"].values()),
        11,
        "Années de création renseignées",
    )

    assert_equal(
        dict(data["periods"]),
        {
            "18e siècle": 1,
            "XIXe siècle": 1,
            "1900–1924": 1,
            "1925–1949": 1,
            "Années 1950": 1,
            "Années 1960": 1,
            "Années 1970": 1,
            "Années 1980": 1,
            "Années 1990": 1,
            "Années 2000": 1,
            "Années 2010": 1,
        },
        "Périodes de création",
    )

    assert_equal(
        nested_dict(data["date_access"]),
        {
            "Avant 1960": {"open": 3, "restricted": 2},
            "1960–1999": {"restricted": 2, "open": 2},
            "À partir de 2000": {"restricted": 1, "open": 1},
        },
        "Accès ouvert par période de création",
    )

    assert_equal(
        sum(data["periodicities"].values()),
        11,
        "Périodicités renseignées",
    )

    assert_equal(
        dict(data["periodicities"]),
        {
            "Autre (un numéro tous les deux ans ou un à deux nᵒˢ/an)": 1,
            "Annuel (1 nᵒ/an)": 2,
            "Semestriel (2 nᵒˢ/an)": 2,
            "Quadrimestriel (3 nᵒˢ/an)": 1,
            "Trimestriel (4 nᵒˢ/an)": 2,
            "Plus de 4 nᵒˢ/an": 1,
            "Parution irrégulière": 1,
            "Parution continue": 1,
        },
        "Périodicités",
    )

    assert_equal(
        dict(data["disciplines"]),
        {
            "Histoire": 1,
            "Archéologie": 2,
            "Économie, gestion, finance, marketing": 2,
            "Droit": 1,
            "Sciences politiques": 1,
            "Sociologie": 1,
            "Anthropologie": 1,
            "Littérature": 1,
            "Information-communication": 1,
            "STM (sciences, technologie, médecine)": 1,
        },
        "Disciplines normalisées",
    )

    assert_equal(
        dict(data["structures"]),
        {
            "Éditeur public": 2,
            "Association": 2,
            "Éditeur privé": 2,
            "Organisme de recherche public": 2,
            "Coédition public/privé": 2,
            "Coédition privé/association": 2,
        },
        "Structures éditoriales",
    )

    assert_equal(
        nested_dict(data["struct_access"]),
        {
            "Éditeur public": {"open": 2},
            "Association": {"restricted": 2},
            "Éditeur privé": {"open": 2},
            "Organisme public de recherche": {"restricted": 2},
            "Coédition éditeur privé & structure publique ou associative": {
                "open": 2,
                "restricted": 2,
            },
        },
        "Accès ouvert par structure éditoriale",
    )

    assert_equal(
        sum(data["rights"].values()),
        11,
        "Droits renseignés",
    )

    assert_equal(
        dict(data["rights"]),
        {
            "Licence Creative Commons": 5,
            "Tous droits réservés": 5,
            "Licence CC ou DR variable pour une même publication": 1,
        },
        "Droits normalisés",
    )

    # Exercise both decimal spellings and the regrouping with independent expected counts.
    from mosar_model import periodicity_label
    assert_equal(periodicity_label("1,5"), "Un à deux numéros par an", "Périodicité 1,5")
    assert_equal(periodicity_label("1.5"), "Un à deux numéros par an", "Périodicité 1.5")
    sample = [dict(rows[0]), dict(rows[0])]
    for row, frequency, access_value in zip(sample, (0.5, "1,5"), ("oui", "non")):
        row[FIXTURE_COLUMNS["periodicity"]] = frequency
        row[FIXTURE_COLUMNS["open_access"]] = access_value
        row[FIXTURE_COLUMNS["discipline"]] = "Histoire"
    crossed = derive(sample, FIXTURE_SOURCE)
    assert_equal(nested_dict(crossed["periodicity_access"]), {
        "Autre (un numéro tous les deux ans ou un à deux nᵒˢ/an)": {"open": 1, "restricted": 1},
    }, "Croisement accès et périodicité")
    assert_equal(nested_dict(crossed["discipline_access"]), {
        "Histoire": {"open": 1, "restricted": 1},
    }, "Croisement accès et discipline")

    from mosar_distributors import DISTRIBUTOR_CATEGORIES, distributor_category, integer_percentages
    assert_equal(integer_percentages([64, 42, 40, 15, 23, 7, 1, 3]), [33, 22, 20, 8, 12, 4, 0, 1], "Arrondi sur 195 revues")
    assert_equal(integer_percentages([1, 1, 1]), [34, 33, 33], "Départage stable")
    assert_equal(integer_percentages([0, 0]), [0, 0], "Corpus sans valeurs")
    assert_equal(distributor_category("Cairn.info|OpenEdition Journals", 1), DISTRIBUTOR_CATEGORIES[1], "Valeur composite exclusive")
    assert_equal(distributor_category("OpenEdition Books", 1), DISTRIBUTOR_CATEGORIES[0], "OpenEdition Books")
    assert_equal(distributor_category("aucun", 1), DISTRIBUTOR_CATEGORIES[7], "Absence explicite")
    assert_equal(distributor_category(None, 1), None, "Valeur manquante")
    try:
        distributor_category("Diffuseur inconnu", 1)
    except SystemExit:
        pass
    else:
        raise AssertionError("Une valeur inconnue doit être rejetée")
    sample_source = StatisticsSource(FIXTURE, "recensement", dict(FIXTURE_COLUMNS, digital_distributor="Diffuseur numérique"))
    sample = [dict(rows[0]), dict(rows[0]), dict(rows[0])]
    for row, raw, state in zip(sample, ("OpenEdition Books", "OpenEdition Journals", None), ("oui", "non", "oui")):
        row["Diffuseur numérique"] = raw
        row[FIXTURE_COLUMNS["open_access"]] = state
    result = derive(sample, sample_source)
    assert_equal(dict(result["distributors"]), {DISTRIBUTOR_CATEGORIES[0]: 2}, "Effectifs diffuseurs exclusifs")
    assert_equal(nested_dict(result["distributor_access"]), {DISTRIBUTOR_CATEGORIES[0]: {"open": 1, "restricted": 1}}, "Croisement accès/diffuseur")

    # Le périmètre du croisement exclut l'absence explicite et les valeurs manquantes.
    from mosar_distributors import distributor_access_groups, NO_DIGITAL_DISTRIBUTION
    sample = [dict(rows[0]) for _ in range(5)]
    for row, raw, state in zip(sample, ("OpenEdition Books", "OpenEdition Journals", "aucun", None, "Cairn.info"), ("oui", "non", "non", "oui", "non")):
        row["Diffuseur numérique"] = raw
        row[FIXTURE_COLUMNS["open_access"]] = state
    result = derive(sample, sample_source)
    groups = distributor_access_groups(result["distributor_access"])
    assert_equal(tuple(groups), tuple(c for c in DISTRIBUTOR_CATEGORIES if c != NO_DIGITAL_DISTRIBUTION), "Ordre des sept catégories numériques")
    assert_equal(result["distributors"][NO_DIGITAL_DISTRIBUTION], 1, "Absence de diffusion conservée dans la ventilation")
    assert_equal(sum(sum(counts.values()) for counts in groups.values()), 3, "Périmètre numérique exclusif")
    assert_equal(dict(groups["OpenEdition Journals"]), {"open": 1, "restricted": 1}, "Accès OpenEdition")
    assert_equal(dict(groups["Cairn.info"]), {"restricted": 1}, "Accès Cairn")
    assert_equal(dict(groups["JSTOR"]), {}, "Catégorie vide sans taux")
    assert_equal(NO_DIGITAL_DISTRIBUTION in groups, False, "Absence de diffusion exclue du croisement")

    print("Fixture statistique : OK")
    print("12 revues fictives contrôlées.")
    print("Toutes les dimensions du tableau de bord sont conformes.")


if __name__ == "__main__":
    main()