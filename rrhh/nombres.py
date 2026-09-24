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
)


def normalize_name(name: str) -> str:
    decomposed = unicodedata.normalize("NFD", name or "")
    without_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    cleaned = re.sub(r"[^A-Z0-9 ]", " ", without_marks.upper())
    return re.sub(r"\s+", " ", cleaned).strip()


def name_tokens(name: str) -> list[str]:
    tokens: list[str] = []
    for token in normalize_name(name).split():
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


def _token_in(token: str, haystack: list[str]) -> bool:
    if token in haystack:
        return True
    return any(
        other.startswith(token) or token.startswith(other)
        for other in haystack
        if min(len(token), len(other)) >= 4
    )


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
    if all(token in longer for token in shorter):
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
    if normalize_name(left) == normalize_name(right):
        score += 50
    if name_tokens(left) and name_tokens(right) and name_tokens(left)[-1] == name_tokens(right)[0]:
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
