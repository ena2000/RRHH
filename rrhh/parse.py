from __future__ import annotations

import re
import unicodedata
from typing import Any

from rrhh.models import CellRef, IncomeKind, IncomeLine
from rrhh.money import parse_loose_number

OVERTIME_DETAIL_REGEX = re.compile(
    r"horas\s+extras?\s*\(\s*([\d]+(?:[.,]\d+)?)\s*hrs?\.?\s*al\s*(\d+)\s*%\s*\)",
    re.I,
)
SECTION_HEADERS = re.compile(r"^(ingresos|egresos|descuentos|aportes)$", re.I)


def classify_concept(concept: str) -> IncomeKind:
    normalized = _normalize_concept(concept)
    if re.match(r"^total\s+ingresos", normalized):
        return "total"
    if OVERTIME_DETAIL_REGEX.search(concept):
        return "horas_extra_detalle"
    if re.match(r"^horas\s+extras?$", normalized) or re.match(r"^h\.?\s*extras?$", normalized):
        return "horas_extra"
    if re.match(r"^sueldo", normalized) or re.match(r"^salario", normalized):
        return "sueldo"
    if re.search(r"fondos?(?:\s+de)?\s+reserva", normalized):
        return "fondos_reserva"
    if re.match(r"^bonificaciones?$", normalized) or re.match(r"^bono$", normalized):
        return "bonificaciones"
    return "other"


def parse_overtime_detail(concept: str) -> dict[str, Any] | None:
    match = OVERTIME_DETAIL_REGEX.search(concept)
    if not match:
        return None
    hours = parse_loose_number(match.group(1))
    percent = parse_loose_number(match.group(2))
    if hours is None or percent is None:
        return None
    return {
        "hours": hours,
        "percent": int(percent),
        "hours_separator": "," if "," in match.group(1) else ".",
    }


def build_overtime_label(hours: float, percent: int, separator: str = ".") -> str:
    hours_text = f"{hours:.2f}"
    if separator == ",":
        hours_text = hours_text.replace(".", ",")
    return f"HORAS EXTRA ({hours_text} hrs. al {percent}%)"


def parse_income_grid(grid: list[list[Any]]) -> list[IncomeLine]:
    ingresos = _find_header(grid, re.compile(r"^ingresos$", re.I))
    if ingresos:
        section_lines = _read_ingresos_section(grid, ingresos)
        if any(line.kind == "horas_extra_detalle" for line in section_lines):
            return section_lines
        if section_lines:
            scanned = _scan_all_concepts(grid)
            if any(line.kind == "horas_extra_detalle" for line in scanned):
                return scanned
            return section_lines
    return _scan_all_concepts(grid)


def extract_employee_name(grid: list[list[Any]], fallback: str) -> str:
    for r, row in enumerate(grid[:12]):
        for c, raw in enumerate(row):
            text = _cell_to_string(raw)
            if re.match(r"^empleado\s*:?$", text, re.I):
                same = re.split(r"empleado\s*:?", text, flags=re.I)
                if len(same) > 1 and same[1].strip():
                    return same[1].strip()
                for neighbor in row[c + 1 :]:
                    label = _cell_to_string(neighbor)
                    if label:
                        return label
            labeled = re.match(r"^empleado\s*:\s*(.+)$", text, re.I)
            if labeled:
                return labeled.group(1).strip()
    return fallback


def _read_ingresos_section(grid: list[list[Any]], header: CellRef) -> list[IncomeLine]:
    lines: list[IncomeLine] = []
    value_col = header.c
    concept_col = max(0, header.c - 1)
    for r in range(header.r + 1, len(grid)):
        row = grid[r] if r < len(grid) else []
        concept_raw = _cell_to_string(_at(row, concept_col))
        amount = parse_loose_number(_at(row, value_col))

        if not concept_raw:
            if lines and _is_mostly_empty(row):
                upcoming = _next_non_empty_concept(grid, r + 1, concept_col)
                if not upcoming or SECTION_HEADERS.match(upcoming) or upcoming.lower().startswith("total"):
                    if upcoming and re.match(r"^total\s+ingresos", upcoming, re.I):
                        continue
                    break
            continue

        if SECTION_HEADERS.match(concept_raw) and not re.match(r"^ingresos$", concept_raw, re.I):
            break
        if amount is None:
            continue

        lines.append(
            _to_income_line(
                concept_raw,
                amount,
                CellRef(r=r, c=concept_col),
                CellRef(r=r, c=value_col),
            )
        )
        if classify_concept(concept_raw) == "total":
            break
    return lines


def _scan_all_concepts(grid: list[list[Any]]) -> list[IncomeLine]:
    lines: list[IncomeLine] = []
    for r, row in enumerate(grid):
        for c, raw in enumerate(row):
            concept = _cell_to_string(raw)
            if not concept:
                continue
            kind = classify_concept(concept)
            if kind == "other" and not OVERTIME_DETAIL_REGEX.search(concept):
                continue
            amount_hit = _find_amount_to_the_right(row, c + 1)
            if not amount_hit:
                continue
            lines.append(
                _to_income_line(
                    concept,
                    amount_hit["amount"],
                    CellRef(r=r, c=c),
                    CellRef(r=r, c=amount_hit["c"]),
                )
            )
    return _dedupe_lines(lines)


def _to_income_line(
    concept: str,
    amount: float,
    concept_cell: CellRef,
    amount_cell: CellRef,
) -> IncomeLine:
    kind = classify_concept(concept)
    detail = parse_overtime_detail(concept)
    return IncomeLine(
        concept=concept.strip(),
        amount=amount,
        kind=kind,
        hours=detail["hours"] if detail else None,
        percent=detail["percent"] if detail else None,
        hours_separator=detail["hours_separator"] if detail else ".",
        concept_cell=concept_cell,
        amount_cell=amount_cell,
    )


def _find_header(grid: list[list[Any]], pattern: re.Pattern[str]) -> CellRef | None:
    for r, row in enumerate(grid):
        for c, raw in enumerate(row):
            text = _cell_to_string(raw)
            if text and pattern.match(text):
                return CellRef(r=r, c=c)
    return None


def _find_amount_to_the_right(row: list[Any], start_col: int) -> dict[str, Any] | None:
    for c in range(start_col, min(len(row), start_col + 4)):
        amount = parse_loose_number(_at(row, c))
        if amount is not None:
            return {"amount": amount, "c": c}
    return None


def _next_non_empty_concept(grid: list[list[Any]], start_row: int, concept_col: int) -> str | None:
    for r in range(start_row, min(len(grid), start_row + 5)):
        concept = _cell_to_string(_at(grid[r], concept_col))
        if concept:
            return concept
    return None


def _is_mostly_empty(row: list[Any]) -> bool:
    return all(cell is None or cell == "" for cell in row)


def _cell_to_string(value: Any) -> str:
    if isinstance(value, str):
        return re.sub(r"\s+", " ", value).strip()
    return ""


def _at(row: list[Any], index: int) -> Any:
    if index < 0 or index >= len(row):
        return None
    return row[index]


def _normalize_concept(concept: str) -> str:
    decomposed = unicodedata.normalize("NFD", concept)
    without_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", without_marks).strip().lower()


def _dedupe_lines(lines: list[IncomeLine]) -> list[IncomeLine]:
    seen: set[str] = set()
    unique: list[IncomeLine] = []
    for line in lines:
        cell = line.concept_cell
        key = f"{cell.r if cell else 'x'}:{cell.c if cell else 'x'}:{line.concept}"
        if key in seen:
            continue
        seen.add(key)
        unique.append(line)
    return unique
