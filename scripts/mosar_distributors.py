"""Classification exclusive de la colonne Diffuseur numérique.

Correspondances validées sur le recensement de décembre 2026.
Les chaînes composites sont des clés complètes, jamais des listes à compter.
"""
import re

GROUPS = (
    ("OpenEdition Journals", (
        "OpenEdition Journals",
        "OpenEdition Books",
    )),
    ("Cairn.info", (
        "Cairn.info",
        "Cairn.info|JSTOR",
        "Cairn.info|JSTOR|Cambridge Core",
        "Cairn.info|OpenEdition Journals",
        "Cairn.info|OpenEdition Journals|JSTOR",
        "EDP Sciences|Cairn.info",
    )),
    ("Grands éditeurs internationaux (Elsevier, Springer, Taylor & Francis, Sage, Wiley, Cambridge)", (
        "Cambridge Core",
        "Cambridge Core|JSTOR",
        "Cambridge|JSTOR",
        "Elsevier (ScienceDirect)",
        "Palgrave Macmillan/Springer",
        "Sage Journals",
        "Springer",
        "Springer Nature Link",
        "Taylor & Francis Online",
        "Wiley Online Library",
    )),
    ("Site propre de la revue + solution OJS/PKP", (
        "Achemenet",
        "Edinum",
        "OJS/PKP",
        "site de la revue hébergé par le CNRS",
        "site web de la revue",
    )),
    ("Site de l'éditeur (ou du laboratoire)", (
        "Brepols",
        "Brill",
        "Classiques Garnier",
        "Edizioni Ca' Foscari",
        "Edizioni ETS",
        "Emerald Group Publishing",
        "ISTE OpenScience",
        "Inderscience",
        "Kluwer Law Online|Jus Mundi",
        "LexisNexis",
        "MDPI",
        "Peeters Online Journals",
        "Peeters Online Journals, Persée",
        "Rivisteweb",
        "Scientific Research Publishing (SCIRP)",
        "site de la société d'histoire du théâtre",
        "site web de l'éditeur (pour Actualités scientifiques - Comptes rendus - Vie de la société qui sont en libre accès) ; Persée et JSTOR (après la barrière mobile)",
        "site web du laboratoire",
    )),
    ("Autres (HAL, pépinières)", (
        "DeVisu",
        "Erudit",
        "HAL",
        "NumeRev",
        "Prairial",
        "Preo",
    )),
    ("JSTOR", (
        "Project Muse|JSTOR",
        "JSTOR",
    )),
    ("Pas de diffusion numérique", (
        "aucun",
    )),
)

DISTRIBUTOR_CATEGORIES = tuple(label for label, _ in GROUPS)
NO_DIGITAL_DISTRIBUTION = "Pas de diffusion numérique"
DISTRIBUTOR_ACCESS_CATEGORIES = tuple(c for c in DISTRIBUTOR_CATEGORIES if c != NO_DIGITAL_DISTRIBUTION)


def distributor_access_groups(source):
    """Périmètre du graphique d'ouverture : sept catégories, ordre inchangé."""
    return {category: source.get(category, {}) for category in DISTRIBUTOR_ACCESS_CATEGORIES}


def normalize(value):
    return "" if value is None else re.sub(r"\s+", " ", str(value).strip()).casefold()

DISTRIBUTOR_MAP = {normalize(raw): label for label, keys in GROUPS for raw in keys}
assert len(DISTRIBUTOR_MAP) == sum(len(keys) for _, keys in GROUPS)

def distributor_category(value, row_number):
    key = normalize(value)
    if key in ("", "?"):
        return None
    if key not in DISTRIBUTOR_MAP:
        raise SystemExit(f"Diffuseur numérique non référencé ligne {row_number}: {value!r}")
    return DISTRIBUTOR_MAP[key]

def integer_percentages(values):
    """Plus forts restes, départage stable par ordre des catégories."""
    total = sum(values)
    if not total:
        return [0] * len(values)
    quotients = [divmod(100 * value, total) for value in values]
    result = [whole for whole, _ in quotients]
    order = sorted(range(len(values)), key=lambda i: (-quotients[i][1], i))
    for i in order[:100 - sum(result)]:
        result[i] += 1
    return result
