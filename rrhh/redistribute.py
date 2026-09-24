from __future__ import annotations

from rrhh.models import AdjustedRol, AdjustmentMeta, IncomeLine
from rrhh.money import round2, sum_amounts
from rrhh.nombres import names_match
from rrhh.parse import build_overtime_label

DEFAULT_OVERTIME_CAP = 48.0
OVERTIME_BONUS = 200.0
TEST_BONUS_AMOUNT = 350.0
TEST_BONUS_OPERATORS = (
    "CARLOS BAQUE",
    "GUIDO BAQUE",
    "HECTOR BAQUE",
    "ALEXIS GUARANDA",
)


def qualifies_for_test_bonus(employee_name: str) -> bool:
    return any(names_match(employee_name, target) for target in TEST_BONUS_OPERATORS)


def redistribute_overtime(
    lines: list[IncomeLine],
    cap: float = DEFAULT_OVERTIME_CAP,
    employee_name: str = "",
) -> AdjustedRol:
    original_lines = [IncomeLine(**line.__dict__) for line in lines]
    overtime_lines = [line for line in original_lines if line.kind == "horas_extra_detalle"]
    original_hours = round2(sum(line.hours or 0 for line in overtime_lines))
    original_overtime_amount = sum_amounts([line.amount for line in overtime_lines])

    if not qualifies_for_test_bonus(employee_name):
        return AdjustedRol(
            original_lines=original_lines,
            adjusted_lines=original_lines,
            meta=_unchanged_meta(
                original_hours,
                original_overtime_amount,
                cap,
                extra="Solo Carlos, Guido, Héctor Baque y Alexis Guaranda reciben los $350 de bonificación en esta prueba.",
            ),
        )

    original_total = _total_ingresos(original_lines) or income_sum_excluding_total(original_lines)
    bonus_amount = min(TEST_BONUS_AMOUNT, original_total)
    leftover = round2(original_total - bonus_amount)
    others = [line for line in original_lines if line.kind not in {"total", "bonificaciones"}]
    scaled_others = _scale_amounts(others, leftover)
    adjusted_lines = _rebuild_lines(original_lines, others, scaled_others, bonus_amount)
    if original_total is not None:
        for line in adjusted_lines:
            if line.kind == "total":
                line.amount = original_total
                break

    adjusted_hours = round2(
        sum(line.hours or 0 for line in adjusted_lines if line.kind == "horas_extra_detalle")
    )
    adjusted_overtime_amount = sum_amounts(
        [line.amount for line in adjusted_lines if line.kind == "horas_extra_detalle"]
    )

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
                f"Prueba: {employee_name or 'este operario'} recibe ${bonus_amount:.2f} "
                f"en BONIFICACIONES. El resto (${leftover:.2f}) se reparte en los demás "
                f"rubros (sueldo, fondos, horas extra 25/50/100). Las horas se quedan. "
                f"El Total Ingresos no cambia."
            ),
        ),
    )


def income_sum_excluding_total(lines: list[IncomeLine]) -> float:
    return sum_amounts([line.amount for line in lines if line.kind != "total"])


def _scale_amounts(lines: list[IncomeLine], leftover: float) -> list[IncomeLine]:
    total_amount = sum_amounts([line.amount for line in lines])
    scaled: list[IncomeLine] = []
    assigned = 0.0
    for index, line in enumerate(lines):
        copy = IncomeLine(**line.__dict__)
        if leftover <= 0 or total_amount <= 0:
            copy.amount = 0.0
        elif index == len(lines) - 1:
            copy.amount = round2(leftover - assigned)
        else:
            copy.amount = round2(leftover * line.amount / total_amount)
            assigned = round2(assigned + copy.amount)
        if copy.kind == "horas_extra_detalle" and copy.percent:
            copy.concept = build_overtime_label(
                copy.hours or 0, copy.percent, copy.hours_separator
            )
        scaled.append(copy)
    return scaled


def _rebuild_lines(
    original_lines: list[IncomeLine],
    original_others: list[IncomeLine],
    scaled: list[IncomeLine],
    bonus_amount: float,
) -> list[IncomeLine]:
    by_id = {id(original): copy for original, copy in zip(original_others, scaled)}
    result: list[IncomeLine] = []
    last_other_index = -1
    existing_bonus_index = -1

    for line in original_lines:
        if line.kind == "bonificaciones":
            existing_bonus_index = len(result)
            result.append(IncomeLine(**line.__dict__))
            continue
        if id(line) in by_id:
            result.append(by_id[id(line)])
            last_other_index = len(result) - 1
            continue
        result.append(IncomeLine(**line.__dict__))

    if bonus_amount > 0:
        if existing_bonus_index >= 0:
            result[existing_bonus_index].amount = bonus_amount
        else:
            bonus = IncomeLine(concept="BONIFICACIONES", amount=bonus_amount, kind="bonificaciones")
            insert_at = (
                last_other_index + 1
                if last_other_index >= 0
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


def _unchanged_meta(
    original_hours: float,
    original_overtime_amount: float,
    cap: float,
    extra: str = "",
) -> AdjustmentMeta:
    if original_hours == 0:
        note = "No hay líneas de horas extra con horas desglosadas."
    else:
        note = f"Las horas extra ({original_hours:.2f} h) no se tocan en esta prueba."
    if extra:
        note = f"{note} {extra}"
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
