from __future__ import annotations

from rrhh.models import AdjustedRol, AdjustmentMeta, IncomeLine
from rrhh.money import round2, sum_amounts
from rrhh.parse import build_overtime_label

DEFAULT_OVERTIME_CAP = 48.0


def redistribute_overtime(
    lines: list[IncomeLine], cap: float = DEFAULT_OVERTIME_CAP
) -> AdjustedRol:
    original_lines = [IncomeLine(**line.__dict__) for line in lines]
    overtime_lines = [line for line in original_lines if line.kind == "horas_extra_detalle"]
    original_hours = round2(sum(line.hours or 0 for line in overtime_lines))
    original_overtime_amount = sum_amounts([line.amount for line in overtime_lines])

    if not overtime_lines or original_hours <= cap:
        return AdjustedRol(
            original_lines=original_lines,
            adjusted_lines=original_lines,
            meta=_unchanged_meta(original_hours, original_overtime_amount, cap),
        )

    remaining_hours = cap
    reduced_by_original: dict[int, IncomeLine] = {}
    ranked = sorted(overtime_lines, key=_overtime_rank)

    for line in ranked:
        original_hours_for_line = line.hours or 0
        keep_hours = round2(min(original_hours_for_line, remaining_hours))
        remaining_hours = round2(remaining_hours - keep_hours)
        if keep_hours <= 0 or original_hours_for_line <= 0:
            continue
        rate = line.amount / original_hours_for_line
        amount = round2(keep_hours * rate)
        reduced = IncomeLine(**line.__dict__)
        reduced.hours = keep_hours
        reduced.amount = amount
        reduced.concept = build_overtime_label(
            keep_hours, line.percent or 100, line.hours_separator
        )
        reduced_by_original[id(line)] = reduced

    reduced = list(reduced_by_original.values())
    adjusted_overtime_amount = sum_amounts([line.amount for line in reduced])
    bonus_amount = round2(original_overtime_amount - adjusted_overtime_amount)
    adjusted_hours = round2(sum(line.hours or 0 for line in reduced))
    adjusted_lines = _rebuild_lines(original_lines, reduced_by_original, bonus_amount)

    original_total = _total_ingresos(original_lines)
    adjusted_total = _total_ingresos(adjusted_lines)
    if original_total is not None and adjusted_total is not None and original_total != adjusted_total:
        for line in adjusted_lines:
            if line.kind == "total":
                line.amount = original_total
                break

    return AdjustedRol(
        original_lines=original_lines,
        adjusted_lines=adjusted_lines,
        meta=AdjustmentMeta(
            changed=True,
            original_hours=original_hours,
            adjusted_hours=adjusted_hours,
            original_overtime_amount=original_overtime_amount,
            adjusted_overtime_amount=adjusted_overtime_amount,
            bonus_amount=bonus_amount,
            cap=cap,
            note=(
                f"Se conservan {adjusted_hours:.2f} h de horas extra (tope {cap:g} h) "
                f"y ${bonus_amount:.2f} pasa a BONIFICACIONES. El total de ingresos no cambia."
            ),
        ),
    )


def income_sum_excluding_total(lines: list[IncomeLine]) -> float:
    return sum_amounts([line.amount for line in lines if line.kind != "total"])


def _overtime_rank(line: IncomeLine) -> int:
    if line.percent == 50:
        return 0
    if line.percent == 100:
        return 1
    return 2


def _rebuild_lines(
    original_lines: list[IncomeLine],
    reduced_by_original: dict[int, IncomeLine],
    bonus_amount: float,
) -> list[IncomeLine]:
    result: list[IncomeLine] = []
    last_overtime_index = -1
    existing_bonus_index = -1

    for line in original_lines:
        if line.kind == "horas_extra_detalle":
            reduced = reduced_by_original.get(id(line))
            if not reduced:
                continue
            result.append(reduced)
            last_overtime_index = len(result) - 1
            continue
        if line.kind == "bonificaciones":
            existing_bonus_index = len(result)
        result.append(IncomeLine(**line.__dict__))

    if bonus_amount > 0:
        if existing_bonus_index >= 0:
            current = result[existing_bonus_index]
            current.amount = round2(current.amount + bonus_amount)
        else:
            bonus = IncomeLine(
                concept="BONIFICACIONES",
                amount=bonus_amount,
                kind="bonificaciones",
            )
            insert_at = (
                last_overtime_index + 1
                if last_overtime_index >= 0
                else _insert_before_total_index(result)
            )
            result.insert(insert_at, bonus)

    return result


def _insert_before_total_index(lines: list[IncomeLine]) -> int:
    for index, line in enumerate(lines):
        if line.kind == "total":
            return index
    return len(lines)


def _total_ingresos(lines: list[IncomeLine]) -> float | None:
    for line in lines:
        if line.kind == "total":
            return round2(line.amount)
    income = [line.amount for line in lines if line.kind != "total"]
    if not income:
        return None
    return sum_amounts(income)


def _unchanged_meta(original_hours: float, original_overtime_amount: float, cap: float) -> AdjustmentMeta:
    if original_hours == 0:
        note = "No hay líneas de horas extra con horas desglosadas."
    else:
        note = f"Las horas extra ({original_hours:.2f} h) no superan el tope de {cap:g} h."
    return AdjustmentMeta(
        changed=False,
        original_hours=original_hours,
        adjusted_hours=original_hours,
        original_overtime_amount=original_overtime_amount,
        adjusted_overtime_amount=original_overtime_amount,
        bonus_amount=0,
        cap=cap,
        note=note,
    )
