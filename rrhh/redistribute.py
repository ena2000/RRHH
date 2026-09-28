from __future__ import annotations

from rrhh.models import AdjustedRol, AdjustmentMeta, IncomeLine
from rrhh.money import round2, sum_amounts
from rrhh.nombres import names_match
from rrhh.parse import build_overtime_label

DEFAULT_OVERTIME_CAP = 48.0
# Carlos, Guido, Héctor Baque y Alexis Guaranda → $350 siempre (prueba).
TEST_BONUS_AMOUNT = 350.0
# Resto de operarios: si pasan de 48 h extra → $250 de bonificación.
CAP_BONUS_AMOUNT = 250.0
# Caso especial: si $250 no cabe (sueldo/fondos), bono fijo $150 y el resto queda.
SPECIAL_CASE_BONUS_AMOUNT = 150.0
# Costo/hora = sueldo / 240 (ej. 482 → $2.008333).
# 25% noche → ×1.25 (~$2.51), 50% extra → ×1.50 (~$3.01), 100% → ×2.00 (~$4.02).
HOURS_PER_MONTH = 240.0
OVERTIME_RATE_FACTOR = {25: 1.25, 50: 1.50, 100: 2.00}
# Fondos de reserva = (SUELDO + BONIFICACIONES + HORAS EXTRA) × 0.0833
FONDOS_RESERVA_RATE = 0.0833
# Solo el sueldo queda fijo. La línea "HORAS EXTRA" sin % es el 25% y también
# se mueve al bucket del 50% junto con el desglose 25/50/100.
FIXED_KINDS = frozenset({"sueldo"})
OT_KINDS = frozenset({"horas_extra", "horas_extra_detalle"})
FONDOS_KIND = "fondos_reserva"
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

    if qualifies_for_test_bonus(employee_name):
        return _apply_bonus(
            original_lines,
            original_hours,
            original_overtime_amount,
            cap,
            bonus_amount=TEST_BONUS_AMOUNT,
            employee_name=employee_name,
            reason=(
                f"Prueba: {employee_name or 'este operario'} recibe ${TEST_BONUS_AMOUNT:.0f} "
                f"en BONIFICACIONES (Carlos, Guido, Héctor Baque o Alexis Guaranda)."
            ),
        )

    if original_hours > cap:
        return _apply_bonus(
            original_lines,
            original_hours,
            original_overtime_amount,
            cap,
            bonus_amount=CAP_BONUS_AMOUNT,
            employee_name=employee_name,
            reason=(
                f"{employee_name or 'Este operario'} pasa de {cap:.0f} h extra "
                f"({original_hours:.2f} h) → ${CAP_BONUS_AMOUNT:.0f} en BONIFICACIONES."
            ),
        )

    # Menos de 48 h (o exactamente el tope): sin bono nuevo, pero todo al 50%.
    return _collapse_to_50_only(
        original_lines,
        original_hours,
        original_overtime_amount,
        cap,
        employee_name=employee_name,
    )


def _apply_bonus(
    original_lines: list[IncomeLine],
    original_hours: float,
    original_overtime_amount: float,
    cap: float,
    *,
    bonus_amount: float,
    employee_name: str,
    reason: str,
) -> AdjustedRol:
    original_total = _total_ingresos(original_lines) or income_sum_excluding_total(original_lines)
    sueldo = sum_amounts([line.amount for line in original_lines if line.kind == "sueldo"])
    other = sum_amounts(
        [
            line.amount
            for line in original_lines
            if line.kind
            not in {"total", "sueldo", "bonificaciones", FONDOS_KIND, *OT_KINDS}
        ]
    )
    had_fondos = any(line.kind == FONDOS_KIND for line in original_lines)
    requested_bonus = bonus_amount
    special_case_note = ""

    # Caso especial ($250): si no caben → bono fijo $150; fondos/HE se quedan.
    if abs(requested_bonus - CAP_BONUS_AMOUNT) < 0.01 and not _bonus_fits(
        requested_bonus, original_total, sueldo, other, keep_fondos_formula=had_fondos
    ):
        bonus_amount = SPECIAL_CASE_BONUS_AMOUNT
        special_case_note = (
            f" Caso especial: no alcanzan ${CAP_BONUS_AMOUNT:.0f}; "
            f"bonificación ${SPECIAL_CASE_BONUS_AMOUNT:.0f} y el resto queda en fondos/HE."
        )
    else:
        max_bonus = _max_bonus_amount(
            original_total, sueldo, other, keep_fondos_formula=had_fondos
        )
        bonus_amount = round2(min(bonus_amount, max_bonus, original_total))
        if bonus_amount + 0.02 < requested_bonus:
            special_case_note = (
                f" Caso especial: el bono se limita a ${bonus_amount:.2f} "
                f"(no alcanza para ${requested_bonus:.0f} sin tocar el SUELDO"
                + (" ni romper FONDOS RESERVA" if had_fondos else "")
                + f"; máximo ${max_bonus:.2f})."
            )

    leftover = round2(original_total - bonus_amount)

    others = [line for line in original_lines if line.kind not in {"total", "bonificaciones"}]
    fixed = [line for line in others if line.kind in FIXED_KINDS]
    flexible = [line for line in others if line.kind not in FIXED_KINDS]
    fixed_sum = sum_amounts([line.amount for line in fixed])
    flexible_budget = round2(max(0.0, leftover - fixed_sum))

    fixed_copies = [IncomeLine(**line.__dict__) for line in fixed]
    flexible_copies = _scale_amounts(flexible, flexible_budget)
    hourly_cost = _hourly_cost_from_sueldo(original_lines)
    _sync_overtime_hours_to_amounts(flexible, flexible_copies, original_hours, cap, hourly_cost)

    scaled_others = _merge_fixed_and_flexible(others, fixed_copies, flexible_copies)
    adjusted_lines = _rebuild_lines(original_lines, others, scaled_others, bonus_amount)
    if original_total is not None:
        for line in adjusted_lines:
            if line.kind == "total":
                line.amount = original_total
                break

    _collapse_overtime_to_50pct(adjusted_lines, hourly_cost)
    _apply_fondos_reserva_formula(adjusted_lines, hourly_cost)
    adjusted_lines = _drop_zero_value_lines(adjusted_lines)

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
                f"{reason} Solo el SUELDO queda fijo. "
                f"HORAS EXTRA (sin %, el 25%) y el desglose 25/100 pasan al 50% "
                f"({adjusted_hours:.2f} h). "
                f"FONDOS RESERVA = (sueldo+bono+HE)×{FONDOS_RESERVA_RATE}. "
                f"El Total Ingresos no cambia.{special_case_note}"
            ),
        ),
    )


def _bonus_fits(
    bonus: float,
    total: float,
    sueldo: float,
    other: float = 0.0,
    *,
    keep_fondos_formula: bool,
) -> bool:
    return (
        bonus
        <= _max_bonus_amount(total, sueldo, other, keep_fondos_formula=keep_fondos_formula) + 0.02
    )


def _max_bonus_amount(
    total: float,
    sueldo: float,
    other: float = 0.0,
    *,
    keep_fondos_formula: bool,
) -> float:
    """Tope de bono sin tocar sueldo (y sin romper fondos×0.0833 si aplica)."""
    if keep_fondos_formula:
        # Con HE=0: (S+B)*(1+r) + O = T  →  B = T/(1+r) - S - O/(1+r)
        room = round2(
            total / (1.0 + FONDOS_RESERVA_RATE)
            - sueldo
            - other / (1.0 + FONDOS_RESERVA_RATE)
        )
        return round2(max(0.0, room))
    return round2(max(0.0, total - sueldo - other))



def income_sum_excluding_total(lines: list[IncomeLine]) -> float:
    return sum_amounts([line.amount for line in lines if line.kind != "total"])


def _merge_fixed_and_flexible(
    others: list[IncomeLine],
    fixed_copies: list[IncomeLine],
    flexible_copies: list[IncomeLine],
) -> list[IncomeLine]:
    fixed_by_id = {
        id(original): copy
        for original, copy in zip(
            [line for line in others if line.kind in FIXED_KINDS],
            fixed_copies,
        )
    }
    flexible_by_id = {
        id(original): copy
        for original, copy in zip(
            [line for line in others if line.kind not in FIXED_KINDS],
            flexible_copies,
        )
    }
    merged: list[IncomeLine] = []
    for line in others:
        if id(line) in fixed_by_id:
            merged.append(fixed_by_id[id(line)])
        else:
            merged.append(flexible_by_id[id(line)])
    return merged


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
        scaled.append(copy)
    return scaled


def _collapse_to_50_only(
    original_lines: list[IncomeLine],
    original_hours: float,
    original_overtime_amount: float,
    cap: float,
    *,
    employee_name: str,
) -> AdjustedRol:
    """Sin bono nuevo: concentra 25/100/HORAS EXTRA en solo 50%. Total Ingresos intacto."""
    adjusted_lines = [IncomeLine(**line.__dict__) for line in original_lines]
    hourly_cost = _hourly_cost_from_sueldo(original_lines)
    had_mixed = _has_non_50_overtime(adjusted_lines)
    if had_mixed:
        _collapse_overtime_to_50pct(adjusted_lines, hourly_cost)
    _apply_fondos_reserva_formula(adjusted_lines, hourly_cost)
    adjusted_lines = _drop_zero_value_lines(adjusted_lines)
    adjusted_hours = round2(
        sum(line.hours or 0 for line in adjusted_lines if line.kind == "horas_extra_detalle")
    )
    adjusted_overtime_amount = sum_amounts(
        [line.amount for line in adjusted_lines if line.kind == "horas_extra_detalle"]
    )
    who = employee_name or "Este operario"
    changed = had_mixed or abs(adjusted_overtime_amount - original_overtime_amount) > 0.02
    if not changed:
        # ¿Cambió fondos?
        orig_f = sum_amounts([line.amount for line in original_lines if line.kind == FONDOS_KIND])
        new_f = sum_amounts([line.amount for line in adjusted_lines if line.kind == FONDOS_KIND])
        changed = abs(orig_f - new_f) > 0.02
    if not changed:
        return AdjustedRol(
            original_lines=original_lines,
            adjusted_lines=adjusted_lines,
            meta=_unchanged_meta(
                original_hours,
                original_overtime_amount,
                cap,
                extra=(
                    f"No llega a {cap:.0f} h extra ({original_hours:.2f} h) y ya está "
                    f"solo al 50%. Sin bonificación nueva "
                    f"(los 4 de prueba llevan ${TEST_BONUS_AMOUNT:.0f}; "
                    f"el resto con más de {cap:.0f} h lleva ${CAP_BONUS_AMOUNT:.0f})."
                ),
            ),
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
            bonus_amount=0,
            cap=cap,
            note=(
                f"{who} no llega a {cap:.0f} h extra ({original_hours:.2f} h): "
                f"sin bonificación nueva. HORAS EXTRA (sin %, el 25%) y el desglose "
                f"25/100 pasan al 50% ({adjusted_hours:.2f} h). "
                f"FONDOS RESERVA = (sueldo+bono+HE)×{FONDOS_RESERVA_RATE}. "
                f"El Total Ingresos no cambia."
            ),
        ),
    )


def _drop_zero_value_lines(lines: list[IncomeLine]) -> list[IncomeLine]:
    """Quita conceptos en $0 o 0 h (excepto Total Ingresos)."""
    kept: list[IncomeLine] = []
    for line in lines:
        if line.kind == "total":
            kept.append(line)
            continue
        amount = line.amount or 0.0
        hours = line.hours
        if abs(amount) < 0.005:
            continue
        if hours is not None and abs(hours) < 0.005:
            continue
        kept.append(line)
    return kept


def _apply_fondos_reserva_formula(
    lines: list[IncomeLine],
    hourly_cost: float | None,
) -> None:
    """
    Solo si el rol original ya trae FONDOS RESERVA:
    FONDOS = (SUELDO + BONIFICACIONES + HORAS EXTRA) × 0.0833.
    Ajusta HE al 50% para que el Total Ingresos siga cuadrando.
    """
    if not any(line.kind == FONDOS_KIND for line in lines):
        return

    total = _total_ingresos(lines)
    if total is None:
        return

    sueldo = sum_amounts([line.amount for line in lines if line.kind == "sueldo"])
    bonus = sum_amounts([line.amount for line in lines if line.kind == "bonificaciones"])
    other = sum_amounts(
        [
            line.amount
            for line in lines
            if line.kind
            not in {"total", "sueldo", "bonificaciones", FONDOS_KIND, *OT_KINDS}
        ]
    )

    # HE*(1+r) + r*(S+B) + S + B + O = T
    numerator = total - sueldo - bonus - other - FONDOS_RESERVA_RATE * (sueldo + bonus)
    if numerator < 0:
        # No alcanza para la fórmula completa con HE>0: HE=0 y fondos = lo que sobre.
        he_amount = 0.0
        fondos_amount = round2(max(0.0, total - sueldo - bonus - other))
    else:
        he_amount = round2(numerator / (1.0 + FONDOS_RESERVA_RATE))
        fondos_amount = round2((sueldo + bonus + he_amount) * FONDOS_RESERVA_RATE)

    # Pequeño ajuste de redondeo sobre fondos para no romper el total.
    provisional = round2(sueldo + bonus + he_amount + fondos_amount + other)
    drift = round2(total - provisional)
    if abs(drift) >= 0.01:
        fondos_amount = round2(fondos_amount + drift)
        if fondos_amount < 0:
            he_amount = round2(max(0.0, he_amount + fondos_amount))
            fondos_amount = 0.0

    _set_overtime_50_amount(lines, he_amount, hourly_cost)
    _set_fondos_reserva_amount(lines, fondos_amount)

    for line in lines:
        if line.kind == "total":
            line.amount = total
            break


def _set_overtime_50_amount(
    lines: list[IncomeLine],
    amount: float,
    hourly_cost: float | None,
) -> None:
    detail = [line for line in lines if line.kind == "horas_extra_detalle"]
    unlabeled = [line for line in lines if line.kind == "horas_extra"]
    target = next((line for line in detail if line.percent == 50), None)
    if target is None and detail:
        target = detail[0]
        target.percent = 50
    if target is None and unlabeled:
        target = unlabeled[0]
        target.kind = "horas_extra_detalle"
        target.percent = 50
        unlabeled = unlabeled[1:]
    if target is None:
        if amount <= 0.005:
            return
        insert_at = _insert_before_total_index(lines)
        target = IncomeLine(
            concept=build_overtime_label(0, 50, "."),
            amount=0.0,
            kind="horas_extra_detalle",
            hours=0.0,
            percent=50,
            hours_separator=".",
        )
        lines.insert(insert_at, target)

    for line in unlabeled:
        line.amount = 0.0
        line.hours = None
    for line in detail:
        if line is target:
            continue
        line.amount = 0.0
        line.hours = 0.0

    rate = None
    if hourly_cost and hourly_cost > 0:
        rate = hourly_cost * OVERTIME_RATE_FACTOR[50]
    target.percent = 50
    target.amount = amount
    if rate and rate > 0 and amount > 0:
        target.hours = round2(amount / rate)
    else:
        target.hours = 0.0 if amount <= 0 else target.hours
    target.concept = build_overtime_label(target.hours or 0, 50, target.hours_separator or ".")


def _set_fondos_reserva_amount(lines: list[IncomeLine], amount: float) -> None:
    fondos = next((line for line in lines if line.kind == FONDOS_KIND), None)
    if fondos is None:
        # Nunca inventar fondos si el rol original no los traía.
        return
    fondos.amount = amount
    if not fondos.concept:
        fondos.concept = "FONDOS RESERVA"


def _has_non_50_overtime(lines: list[IncomeLine]) -> bool:
    for line in lines:
        if line.kind == "horas_extra" and (line.amount or 0) > 0:
            return True
        if (
            line.kind == "horas_extra_detalle"
            and line.percent
            and line.percent != 50
            and ((line.amount or 0) > 0 or (line.hours or 0) > 0)
        ):
            return True
    return False


def _collapse_overtime_to_50pct(lines: list[IncomeLine], hourly_cost: float | None) -> None:
    """Concentra HORAS EXTRA (25% oculto) + detalle 25/50/100 en una sola línea al 50%."""
    unlabeled = [line for line in lines if line.kind == "horas_extra"]
    detail = [line for line in lines if line.kind == "horas_extra_detalle" and line.percent]
    if not unlabeled and not detail:
        return

    total_amount = sum_amounts([line.amount for line in unlabeled + detail])

    target = next((line for line in detail if line.percent == 50), None)
    if target is None and detail:
        target = detail[0]
        target.percent = 50
    if target is None and unlabeled:
        # Sin desglose: convertir la primera HORAS EXTRA en línea al 50%.
        target = unlabeled[0]
        target.kind = "horas_extra_detalle"
        target.percent = 50
        unlabeled = unlabeled[1:]

    rate = None
    if hourly_cost and hourly_cost > 0:
        rate = hourly_cost * OVERTIME_RATE_FACTOR[50]
    elif target.hours and target.hours > 0 and target.amount > 0:
        rate = target.amount / target.hours

    for line in unlabeled:
        line.amount = 0.0
        line.hours = None

    for line in detail:
        if line is target:
            continue
        line.amount = 0.0
        line.hours = 0.0
        if line.percent:
            line.concept = build_overtime_label(
                0.0, line.percent, line.hours_separator or "."
            )

    if target is not None:
        target.percent = 50
        target.amount = total_amount
        if rate and rate > 0 and total_amount > 0:
            target.hours = round2(total_amount / rate)
        else:
            target.hours = 0.0
        target.concept = build_overtime_label(
            target.hours or 0, 50, target.hours_separator or "."
        )


def _hourly_cost_from_sueldo(lines: list[IncomeLine]) -> float | None:
    """Costo hora base = sueldo original / 240."""
    for line in lines:
        if line.kind == "sueldo" and line.amount > 0:
            return line.amount / HOURS_PER_MONTH
    return None


def _overtime_hour_rate(percent: int | None, hourly_cost: float | None, original: IncomeLine) -> float | None:
    if percent and hourly_cost and percent in OVERTIME_RATE_FACTOR:
        return hourly_cost * OVERTIME_RATE_FACTOR[percent]
    if original.hours and original.hours > 0 and original.amount > 0:
        return original.amount / original.hours
    return None


def _sync_overtime_hours_to_amounts(
    originals: list[IncomeLine],
    scaled: list[IncomeLine],
    original_hours: float,
    cap: float,
    hourly_cost: float | None = None,
) -> None:
    """Horas = monto ÷ tarifa oficial (sueldo/240 × factor); piso en `cap` si alcanza."""
    pairs = [
        (original, copy)
        for original, copy in zip(originals, scaled)
        if copy.kind == "horas_extra_detalle" and original.percent
    ]
    if not pairs:
        return

    for original, copy in pairs:
        rate = _overtime_hour_rate(copy.percent, hourly_cost, original)
        if rate and rate > 0 and copy.amount > 0:
            copy.hours = round2(copy.amount / rate)
        elif original.hours and original.amount > 0:
            copy.hours = round2(original.hours * copy.amount / original.amount)
        else:
            copy.hours = 0.0

    adjusted_total = round2(sum(copy.hours or 0 for _, copy in pairs))
    floor = cap if original_hours >= cap else 0.0
    if floor > 0 and 0 < adjusted_total < floor:
        cost_for_floor = 0.0
        for original, copy in pairs:
            rate = _overtime_hour_rate(copy.percent, hourly_cost, original) or 0.0
            share = (copy.hours or 0) / adjusted_total
            cost_for_floor = round2(cost_for_floor + floor * share * rate)
        ot_budget = sum_amounts([copy.amount for _, copy in pairs])
        if cost_for_floor <= ot_budget + 0.02:
            factor = floor / adjusted_total
            assigned = 0.0
            for index, (_, copy) in enumerate(pairs):
                if index == len(pairs) - 1:
                    copy.hours = round2(floor - assigned)
                else:
                    copy.hours = round2((copy.hours or 0) * factor)
                    assigned = round2(assigned + (copy.hours or 0))

    for _, copy in pairs:
        if copy.percent:
            copy.concept = build_overtime_label(
                copy.hours or 0, copy.percent, copy.hours_separator or "."
            )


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
        note = f"Las horas extra ({original_hours:.2f} h) no se tocan."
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
