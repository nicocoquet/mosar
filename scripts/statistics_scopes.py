"""Périmètres institutionnels : sélection avant tout calcul statistique."""
from contextlib import contextmanager
from contextvars import ContextVar

INSTITUTIONS = {
    "upn": "Université Paris Nanterre",
    "up1": "Université Paris 1 Panthéon-Sorbonne",
}
_CURRENT = ContextVar("statistics_scope", default=None)


def current_scope():
    return _CURRENT.get()


@contextmanager
def publication_scope(scope):
    if scope is not None and scope not in INSTITUTIONS:
        raise ValueError(f"Périmètre inconnu : {scope}")
    token = _CURRENT.set(scope)
    try:
        yield
    finally:
        _CURRENT.reset(token)


def select_rows(rows, source, scope):
    if scope is None:
        return rows
    if scope not in INSTITUTIONS:
        raise ValueError(f"Périmètre inconnu : {scope}")
    column = source.columns[scope]
    if not rows or any(column not in row for row in rows):
        raise ValueError(f"Colonne de périmètre absente : {column}")
    # Même règle que journals_model.normalize_perimetre.
    selected = [row for row in rows if str(row[column]).strip() == "1"]
    if not selected:
        raise ValueError(f"Périmètre vide : {scope} ; vérifier le recensement")
    return selected
