from __future__ import annotations

from datetime import time

from rrhh.asistencia import AttendanceDay, AttendanceEmployee, AttendanceReport
from rrhh.models import ProcessedRol
from rrhh.money import round2
from rrhh.nombres import best_name_match
from rrhh.redistribute import DEFAULT_OVERTIME_CAP

ATTR = {50: "extra_50", 25: "extra_25", 100: "extra_100"}


def overtime_hours_from_lines(lines, only_detail: bool = True) -> dict[int, dict[str, float]]:
    totals: dict[int, dict[str, float]] = {}
    for line in lines:
        if only_detail and line.kind != "horas_extra_detalle":
            continue
        if not line.percent:
            continue
        bucket = totals.setdefault(int(line.percent), {"hours": 0.0, "amount": 0.0})
        bucket["hours"] = round2(bucket["hours"] + (line.hours or 0))
        bucket["amount"] = round2(bucket["amount"] + line.amount)
    return totals


def adjusted_overtime_hours(rol: ProcessedRol) -> dict[int, dict[str, float]]:
    return overtime_hours_from_lines(rol.adjusted.adjusted_lines)


def original_overtime_hours(rol: ProcessedRol) -> dict[int, dict[str, float]]:
    return overtime_hours_from_lines(rol.adjusted.original_lines)


def apply_roles_to_attendance(
    report: AttendanceReport,
    roles: list[ProcessedRol],
    cap: float = DEFAULT_OVERTIME_CAP,
) -> AttendanceReport:
    """Reescribe extras de asistencia para que coincidan con las horas del rol."""
    for employee in report.employees:
        employee.snapshot_clock_hours()

    names = [employee.name for employee in report.employees]
    matched: set[str] = set()

    for rol in roles:
        if rol.error:
            continue
        found = best_name_match(rol.employee_name, names)
        if not found:
            continue
        employee = next(item for item in report.employees if item.name == found)
        # Tras bono el rol solo deja 50% (25/100 = 0). Sin bono conserva el desglose original.
        ot = adjusted_overtime_hours(rol)
        targets = {
            50: ot.get(50, {"hours": 0.0})["hours"],
            25: ot.get(25, {"hours": 0.0})["hours"],
            100: ot.get(100, {"hours": 0.0})["hours"],
        }
        apply_target_hours(employee, targets)
        employee.adjusted_to_rol = True
        employee.rol_name = rol.employee_name
        matched.add(found)

    report.modified = True
    return report


def apply_target_hours(employee: AttendanceEmployee, targets: dict[int, float]) -> None:
    complete = [day for day in employee.days if day.clock_in and day.clock_out]
    base_days = complete or list(employee.days)
    for percent in (50, 25, 100):
        wanted = round2(targets.get(percent, 0.0) or 0.0)
        attr = ATTR[percent]
        if wanted <= 0:
            for day in employee.days:
                setattr(day, attr, 0.0)
            continue
        pool = [day for day in base_days if getattr(day, attr) > 0]
        if not pool:
            pool = _fallback_days(base_days, percent)
        if not pool and base_days:
            pool = [base_days[-1]]
        if not pool:
            continue
        _set_hours_on_days(pool, attr, wanted)
        for day in employee.days:
            if day not in pool:
                setattr(day, attr, 0.0)

    for day in employee.days:
        _refresh_day_note(day)


def _set_hours_on_days(days: list[AttendanceDay], attr: str, wanted: float) -> None:
    weights = [getattr(day, attr) for day in days]
    if sum(weights) <= 0:
        weights = [1.0] * len(days)
    total_weight = sum(weights)
    assigned = 0.0
    for index, day in enumerate(days):
        if index == len(days) - 1:
            setattr(day, attr, round2(wanted - assigned))
            continue
        share = round2(wanted * (weights[index] / total_weight))
        setattr(day, attr, share)
        assigned = round2(assigned + share)


def _fallback_days(days: list[AttendanceDay], percent: int) -> list[AttendanceDay]:
    usable = [day for day in days if day.clock_in and day.clock_out]
    if not usable:
        usable = list(days)
    if percent == 100:
        rest = [day for day in usable if day.weekday in {"Sábado", "Domingo"} or "feriado" in (day.note or "").lower()]
        return rest or usable
    if percent == 25:
        night = [
            day
            for day in usable
            if (day.clock_out and day.clock_in and day.clock_out.date() > day.clock_in.date())
            or (day.clock_out and day.clock_out.time() >= time(19, 0))
        ]
        return night or [day for day in usable if day.weekday not in {"Sábado", "Domingo"}] or usable
    weekdays = [day for day in usable if day.weekday not in {"Sábado", "Domingo"}]
    return weekdays or usable


def _proportional_cap(employee: AttendanceEmployee, cap: float) -> dict[int, float]:
    total = employee.extra_50 + employee.extra_25 + employee.extra_100
    if total <= 0:
        return {50: 0.0, 25: 0.0, 100: 0.0}
    raw = {
        50: cap * employee.extra_50 / total,
        25: cap * employee.extra_25 / total,
        100: cap * employee.extra_100 / total,
    }
    rounded = {percent: round2(value) for percent, value in raw.items()}
    leftover = round2(cap - sum(rounded.values()))
    if leftover != 0:
        biggest = max(rounded, key=lambda percent: rounded[percent])
        rounded[biggest] = round2(rounded[biggest] + leftover)
    return rounded


def _refresh_day_note(day: AttendanceDay) -> None:
    bits: list[str] = []
    if day.extra_50:
        bits.append("50% después de las 17:00")
    if day.extra_25:
        bits.append("25% noche")
    if day.extra_100:
        bits.append("100% fin de semana o feriado")
    if bits:
        day.note = "Ajustado al rol · " + "; ".join(bits)
    elif day.clock_in and day.clock_out:
        day.note = "Ajustado al rol · sin extra"
    else:
        day.note = day.note or "Falta entrada o salida"
