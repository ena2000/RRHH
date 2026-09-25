from __future__ import annotations

import re
import unicodedata

_SKIP = {"DE", "DEL", "LA", "LAS", "LOS", "Y", "DA", "DO", "DOS"}
_KNOWN_SURNAMES = (
    "GUARANDA",
    "RONQUILLO",
    "BAQUE",
    "MALATS",
    "CASTRO",
    "PEREZ",
    "MORAN",
    "UGALDE",
    "MENDEZ",
    "ANDRADE",
    "CEDENO",
    "COELLO",
    "VARGAS",
    "MORALES",
    "PANTA",
    "FIGUEROA",
)


def normalize_name(name: str) -> str:
    decomposed = unicodedata.normalize("NFD", name or "")
    without_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    cleaned = re.sub(r"[^A-Z0-9 ]", " ", without_marks.upper())
    return re.sub(r"\s+", " ", cleaned).strip()


def name_tokens(name: str) -> list[str]:
    """Tokens de nombre; ignora IDs numéricos del reloj (p. ej. '68', 'Alexandra 25')."""
    tokens: list[str] = []
    for token in normalize_name(name).split():
        if not token or token in _SKIP:
            continue
        if token.isdigit():
            continue
        # ID pegado al final: "Name68" → "Name"
        token = re.sub(r"\d+$", "", token)
        if not token or token in _SKIP:
            continue
        tokens.extend(_unglue_token(token))
    return tokens


def _unglue_token(token: str) -> list[str]:
    for surname in sorted(_KNOWN_SURNAMES, key=len, reverse=True):
        if token != surname and token.endswith(surname) and len(token) > len(surname) + 2:
            given = token[: -len(surname)]
            if given.isalpha():
                return [given, surname]
    return [token]


def _edit_distance_le1(a: str, b: str) -> bool:
    """True si a y b son iguales o distan a lo sumo 1 edición (ins/del/sub)."""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la > lb:
        a, b, la, lb = b, a, lb, la
    # a más corto o igual que b
    if la == lb:
        diffs = sum(1 for x, y in zip(a, b) if x != y)
        return diffs <= 1
    # inserción de 1 char en a → b
    i = j = 0
    skipped = False
    while i < la and j < lb:
        if a[i] == b[j]:
            i += 1
            j += 1
            continue
        if skipped:
            return False
        skipped = True
        j += 1
    return True


def _tokens_similar(token: str, other: str) -> bool:
    if token == other:
        return True
    # Prefijo (Alexandr ≈ Alejandro) con mínimo de 4 letras.
    if min(len(token), len(other)) >= 4 and (other.startswith(token) or token.startswith(other)):
        return True
    # Typos leves (franciso/francisco, mrales/morales, stalyn/stalin).
    if min(len(token), len(other)) >= 6 and _edit_distance_le1(token, other):
        return True
    return False


def _token_in(token: str, haystack: list[str]) -> bool:
    return any(_tokens_similar(token, other) for other in haystack)


def names_match(left: str, right: str) -> bool:
    a = normalize_name(left)
    b = normalize_name(right)
    if not a or not b:
        return False
    if a == b:
        return True

    ta = name_tokens(left)
    tb = name_tokens(right)
    if len(ta) < 2 or len(tb) < 2:
        return False

    shorter, longer = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if all(_token_in(token, longer) for token in shorter):
        return True

    # Apellido + apellido (formato ecuatoriano) coinciden.
    if ta[0] == tb[0] and ta[1] == tb[1]:
        return True

    # Reloj "Hector Baque" ↔ rol "BAQUE RONQUILLO HECTOR LUIS"
    # No mezclar Guido, Carlos y Héctor solo por el apellido.
    if len(shorter) == 2 and _token_in(shorter[1], longer):
        return _token_in(shorter[0], longer)

    set_a, set_b = set(ta), set(tb)
    overlap = set_a & set_b
    return len(overlap) >= 3 and (set_a <= set_b or set_b <= set_a)


def name_score(left: str, right: str) -> int:
    if not names_match(left, right):
        return 0
    ta, tb = set(name_tokens(left)), set(name_tokens(right))
    score = len(ta & tb) * 10
    # Premia overlaps fuzzy (mismo conteo aproximado vía tokens similares).
    for token in ta:
        if token not in tb and _token_in(token, list(tb)):
            score += 5
    if normalize_name(left) == normalize_name(right):
        score += 50
    left_tokens, right_tokens = name_tokens(left), name_tokens(right)
    if left_tokens and right_tokens and left_tokens[-1] == right_tokens[0]:
        score += 5
    return score


def best_name_match(needle: str, candidates: list[str]) -> str | None:
    ranked = sorted(
        ((name_score(needle, candidate), candidate) for candidate in candidates),
        reverse=True,
    )
    if ranked and ranked[0][0] > 0:
        return ranked[0][1]
    return None
