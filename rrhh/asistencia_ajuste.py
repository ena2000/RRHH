from __future__ import annotations

import math
from calendar import monthrange
from datetime import date, datetime, timedelta, time

from rrhh.asistencia import (
    AttendanceDay,
    AttendanceEmployee,
    AttendanceEvent,
    AttendanceReport,
    weekday_name,
)
from rrhh.feriados import ecuador_holidays, is_rest_day
from rrhh.models import ProcessedRol
from rrhh.money import round2
from rrhh.nombres import best_name_match
from rrhh.redistribute import DEFAULT_OVERTIME_CAP

# Con extras: entrada ~06:00 (5:45–6:20). Sin extras: oficina ~08:30 (7:50–8:20).
BASE_REGULAR_HOURS = 8.0
DAY_WINDOW_START = time(6, 0)
DAY_WINDOW_END = time(19, 0)
# Si hace falta para igualar el rol, la salida puede pasar de las 19:00.
DAY_WINDOW_END_EXTENDED = time(22, 0)
ENTRY_EARLIEST = time(5, 45)
ENTRY_LATEST = time(6, 20)
OFFICE_ENTRY = time(8, 30)
OFFICE_ENTRY_EARLIEST = time(7, 50)
OFFICE_ENTRY_LATEST = time(8, 20)
OFFICE_DAY_END = time(18, 0)
# Sin extras: 8 h pagadas + ~55–70 min (comida/pausas) → salida ~17:04–17:14.
OFFICE_PAD_MINUTES = (55, 60, 65, 69, 70)
# Almuerzo solo entre 12:00 y 14:00 (25 / 30 / 35 min).
LUNCH_MINUTES_OPTIONS = (25, 30, 35)
LUNCH_WINDOW_START = time(12, 0)
LUNCH_WINDOW_END = time(14, 0)
PUNCH_JITTER_MINUTES = (-5, -3, -2, 0, 2, 3, 5)
MAX_DAY_SPAN_HOURS = 13.0  # preferido ~06:00 → 19:00
MAX_EXTRA_PER_DAY = round2(MAX_DAY_SPAN_HOURS - BASE_REGULAR_HOURS)  # 5 h preferido
# Tope duro por día si hay pocos laborables (sigue igualando el rol).
HARD_MAX_EXTRA_PER_DAY = 10.0
MAX_HUMAN_SHIFT_HOURS = MAX_DAY_SPAN_HOURS
EARLY_ENTRY = DAY_WINDOW_START
EARLIER_ENTRY = ENTRY_EARLIEST
SCHEDULE_EARLY = "early"
SCHEDULE_OFFICE = "office"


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
    extra_holidays: set[date] | None = None,
) -> AttendanceReport:
    """Ajusta extras al rol; sin extras → 8 h ~08:30; sin noche ni fines/feriados."""
    for employee in report.employees:
        employee.snapshot_clock_hours()

    names = [employee.name for employee in report.employees]
    year = report.year or date.today().year
    holidays = ecuador_holidays(year) | (extra_holidays or set())
    matched: set[str] = set()

    for rol in roles:
        if rol.error:
            continue
        found = best_name_match(rol.employee_name, names)
        if not found:
            continue
        employee = next(item for item in report.employees if item.name == found)
        ot = adjusted_overtime_hours(rol)
        targets = {
            50: ot.get(50, {"hours": 0.0})["hours"],
            25: ot.get(25, {"hours": 0.0})["hours"],
            100: ot.get(100, {"hours": 0.0})["hours"],
        }
        apply_target_hours(employee, targets, holidays=holidays)
        employee.adjusted_to_rol = True
        employee.rol_name = rol.employee_name
        matched.add(employee.name)

    # Sin rol o sin match: no ganan extras → jornada normal 8 h (corrige olvidos/noche).
    for employee in report.employees:
        if employee.name in matched:
            continue
        apply_target_hours(
            employee,
            {50: 0.0, 25: 0.0, 100: 0.0},
            holidays=holidays,
        )
        employee.adjusted_to_rol = True

    _rebuild_events_for_adjusted(report)
    report.modified = True
    return report


def day_clock_span_hours(day: AttendanceDay) -> float:
    if not day.clock_in or not day.clock_out:
        return 0.0
    end = day.clock_out
    if end <= day.clock_in:
        end = end + timedelta(days=1)
    return round2((end - day.clock_in).total_seconds() / 3600.0)


def apply_target_hours(
    employee: AttendanceEmployee,
    targets: dict[int, float],
    holidays: set[date] | None = None,
) -> None:
    """
    - Ordinarias = 8 h.
    - Con extras: 50% solo laborables ~06:00–19:00 (preferido).
    - Las HE de asistencia SIEMPRE igualan el rol (para todos).
    - Si faltan días, se agregan laborables del mes; si aún no caben, sube el tope/día.
    - Sin extras: jornada oficina ~08:30–17:10 (olvido de marca / sin HE).
    - Fines de semana / feriados: sin marcaciones.
    """
    holidays = holidays or set()
    for day in employee.days:
        if day.clock_in and not day.clock_out:
            day.clock_out = day.clock_in + timedelta(hours=BASE_REGULAR_HOURS)

    _dedupe_days_by_date(employee)

    # Todo el cupo del rol (50/25/100) se programa solo como 50%.
    wanted_50 = round2(
        (targets.get(50, 0.0) or 0.0)
        + (targets.get(25, 0.0) or 0.0)
        + (targets.get(100, 0.0) or 0.0)
    )
    schedule = SCHEDULE_EARLY if wanted_50 > 0.02 else SCHEDULE_OFFICE

    if wanted_50 > 0.02:
        _ensure_workdays_for_overtime(employee, wanted_50, holidays)

    stamped = [day for day in employee.days if day.clock_in and day.clock_out]
    # Con HE: también cuentan laborables sintetizados (aún sin marca).
    candidates = employee.days if wanted_50 > 0.02 else stamped
    if not candidates and not stamped:
        return

    workdays = [day for day in candidates if _is_workday(day, holidays)]
    workday_ids = {id(day) for day in workdays}

    for day in employee.days:
        day.extra_50 = 0.0
        day.extra_25 = 0.0
        day.extra_100 = 0.0

    if wanted_50 > 0 and workdays:
        _assign_overtime_exact(workdays, wanted_50)

    for day in workdays:
        extras = round2(day.extra_50)
        needed = round2(BASE_REGULAR_HOURS + extras) if extras > 0 else BASE_REGULAR_HOURS
        _reshape_within_day_window(
            day,
            needed,
            schedule=schedule,
            allow_extend=extras > MAX_EXTRA_PER_DAY + 0.02,
        )
        span = day_clock_span_hours(day)
        # Sin extras: Horas total = 8 h pagadas (almuerzo no suma a "Horas total").
        if extras <= 0:
            day.regular_hours = BASE_REGULAR_HOURS
        else:
            day.regular_hours = round2(max(0.0, span - extras))
        _refresh_day_note(day)

    # Fin de semana / feriado u otros no laborables: sin marcaciones.
    for day in employee.days:
        if id(day) in workday_ids:
            continue
        if day.clock_in or day.clock_out or not _is_workday(day, holidays):
            day.clock_in = None
            day.clock_out = None
            day.regular_hours = 0.0
            day.extra_50 = 0.0
            day.extra_25 = 0.0
            day.extra_100 = 0.0
            if not _is_workday(day, holidays):
                day.note = "Ajustado al rol · sin jornada (fin de semana/feriado)"
            else:
                day.note = day.note or "Sin jornada"



def _dedupe_days_by_date(employee: AttendanceEmployee) -> None:
    """Una sola fila por fecha (evita dobles del PDF o del armado)."""
    best: dict[date, AttendanceDay] = {}
    order: list[date] = []
    for day in employee.days:
        if not day.day:
            continue
        prev = best.get(day.day)
        if prev is None:
            best[day.day] = day
            order.append(day.day)
            continue
        # Preferir el que tenga entrada/salida; si ambos, el de mayor span.
        prev_ok = bool(prev.clock_in and prev.clock_out)
        cur_ok = bool(day.clock_in and day.clock_out)
        if cur_ok and not prev_ok:
            best[day.day] = day
        elif cur_ok and prev_ok:
            if day_clock_span_hours(day) > day_clock_span_hours(prev):
                best[day.day] = day
    employee.days = [best[d] for d in order]


def _is_workday(day: AttendanceDay, holidays: set[date]) -> bool:
    if day.weekday in {"Sábado", "Domingo"}:
        return False
    if is_rest_day(day.day, holidays):
        return False
    return True


def _assign_overtime_exact(workdays: list[AttendanceDay], wanted_50: float) -> None:
    """Reparte todas las HE del rol; si no caben al tope preferido, sube el cupo/día."""
    if not workdays or wanted_50 <= 0:
        return
    n = len(workdays)
    preferred_cap = MAX_EXTRA_PER_DAY
    if round2(n * preferred_cap) + 0.02 < wanted_50:
        # Sube el tope lo justo para que quepa todo (igualar rol).
        preferred_cap = round2(max(MAX_EXTRA_PER_DAY, wanted_50 / n))
        preferred_cap = round2(min(HARD_MAX_EXTRA_PER_DAY, preferred_cap + 0.01))

    remaining = {id(day): preferred_cap for day in workdays}
    assigned = _distribute_capped(workdays, "extra_50", wanted_50, remaining)
    leftover = round2(wanted_50 - assigned)
    if leftover <= 0.02:
        return

    # Último recurso: repartir el sobrante aunque pase el tope preferido.
    bump = round2((leftover / n) + 0.01)
    for day in workdays:
        remaining[id(day)] = round2(remaining.get(id(day), 0.0) + bump)
    assigned2 = _distribute_capped(workdays, "extra_50", leftover, remaining)
    leftover2 = round2(leftover - assigned2)
    if leftover2 <= 0.02:
        return
    # Centavos/residuo al primer día con hueco o al primero.
    target = workdays[0]
    for day in workdays:
        if day.extra_50 < HARD_MAX_EXTRA_PER_DAY:
            target = day
            break
    target.extra_50 = round2(target.extra_50 + leftover2)


def _ensure_workdays_for_overtime(
    employee: AttendanceEmployee,
    wanted_50: float,
    holidays: set[date],
) -> None:
    """Agrega laborables del mes hasta poder colocar las HE (tope preferido 5 h/día)."""
    if wanted_50 <= 0:
        return
    existing = {day.day for day in employee.days if day.day}
    if not existing:
        return

    months = {(d.year, d.month) for d in existing}
    needed_days = max(1, int(math.ceil(wanted_50 / MAX_EXTRA_PER_DAY - 1e-9)))

    current_workdays = [
        day for day in employee.days if day.day and _is_workday(day, holidays)
    ]
    if len(current_workdays) >= needed_days:
        return

    candidates: list[date] = []
    for year, month in sorted(months):
        _, last = monthrange(year, month)
        for day_num in range(1, last + 1):
            d = date(year, month, day_num)
            if d in existing:
                continue
            if is_rest_day(d, holidays):
                continue
            candidates.append(d)

    for d in candidates:
        if len([day for day in employee.days if day.day and _is_workday(day, holidays)]) >= needed_days:
            break
        employee.days.append(
            AttendanceDay(
                day=d,
                weekday=weekday_name(d),
                clock_in=None,
                clock_out=None,
                note="Jornada agregada para igualar HE del rol",
            )
        )
    employee.days.sort(key=lambda item: item.day or date.min)


def _reshape_within_day_window(
    day: AttendanceDay,
    needed_hours: float,
    *,
    schedule: str = SCHEDULE_EARLY,
    allow_extend: bool = False,
) -> None:
    """Inicio/Fin el mismo día; entrada irregular; el reloj incluye almuerzo (~20–30 min)."""
    if not day.day:
        return
    # Con HE altas (para igualar rol) no se recorta el tramo pagado.
    if schedule == SCHEDULE_OFFICE:
        paid = max(BASE_REGULAR_HOURS, min(needed_hours, MAX_DAY_SPAN_HOURS))
    elif allow_extend:
        paid = max(BASE_REGULAR_HOURS, needed_hours)
    else:
        paid = max(BASE_REGULAR_HOURS, min(needed_hours, MAX_DAY_SPAN_HOURS))
    lunch_min = _lunch_minutes(day)
    if schedule == SCHEDULE_OFFICE:
        pad = OFFICE_PAD_MINUTES[(day.day.day + day.day.month * 3) % len(OFFICE_PAD_MINUTES)]
        wall_minutes = int(round(paid * 60)) + pad
    else:
        wall_minutes = int(round(paid * 60)) + lunch_min
    start = datetime.combine(day.day, _natural_entry_time(day, schedule=schedule))
    end = start + timedelta(minutes=wall_minutes)
    if schedule == SCHEDULE_OFFICE:
        earliest = datetime.combine(day.day, OFFICE_ENTRY_EARLIEST)
        latest = datetime.combine(day.day, OFFICE_DAY_END)
    else:
        earliest = datetime.combine(day.day, ENTRY_EARLIEST)
        latest = datetime.combine(
            day.day,
            DAY_WINDOW_END_EXTENDED if allow_extend else DAY_WINDOW_END,
        )
    if end > latest:
        overflow = end - latest
        start = max(earliest, start - overflow)
        end = start + timedelta(minutes=wall_minutes)
        if end > latest and not allow_extend:
            end = latest
        elif end > latest and allow_extend:
            # Mantener la duración pagada aunque pase el tope de ventana.
            end = start + timedelta(minutes=wall_minutes)
    day.clock_in = start
    day.clock_out = end
    _ensure_span_covers_lunch(day, lunch_min if schedule != SCHEDULE_OFFICE else _lunch_minutes(day))


def _ensure_span_covers_lunch(day: AttendanceDay, lunch_min: int) -> None:
    """La jornada debe cubrir el almuerzo (12:00–14:00)."""
    if not (day.day and day.clock_in and day.clock_out):
        return
    window_start = datetime.combine(day.day, LUNCH_WINDOW_START)
    window_end = datetime.combine(day.day, LUNCH_WINDOW_END)
    lunch_end_needed = window_start + timedelta(minutes=lunch_min)
    if day.clock_in >= window_start:
        day.clock_in = min(day.clock_in, window_start - timedelta(minutes=30))
    if day.clock_out < lunch_end_needed:
        day.clock_out = max(lunch_end_needed, window_end)


def _natural_entry_time(day: AttendanceDay, *, schedule: str = SCHEDULE_EARLY) -> time:
    """Entrada temprana (~06:00) o de oficina (~08:30), estable por fecha."""
    if schedule == SCHEDULE_OFFICE:
        # 07:50, 08:05, 08:15, 08:10… alrededor de 08:30.
        offsets = (-40, -25, -20, -15, -10, -5, 0, 5, -30, -35)
        base = OFFICE_ENTRY
        earliest = OFFICE_ENTRY_EARLIEST
        latest = OFFICE_ENTRY_LATEST
    else:
        offsets = (-10, -8, -5, -3, -1, 2, 3, 5, 7, 8, 10, 12, 15)
        base = DAY_WINDOW_START
        earliest = ENTRY_EARLIEST
        latest = ENTRY_LATEST
    seed = (day.day.day * 7 + day.day.month * 13 + day.day.year) % len(offsets)
    stamped = datetime.combine(day.day, base) + timedelta(minutes=offsets[seed])
    lo = datetime.combine(day.day, earliest)
    hi = datetime.combine(day.day, latest)
    return min(max(stamped, lo), hi).time()


def _lunch_minutes(day: AttendanceDay) -> int:
    return LUNCH_MINUTES_OPTIONS[(day.day.day + day.day.month * 3) % len(LUNCH_MINUTES_OPTIONS)]


def _lunch_start_in_window(day: AttendanceDay, lunch_min: int) -> datetime:
    """Inicio de comida dentro de 12:00–14:00 (la comida termina ≤ 14:00)."""
    max_offset = max(0, 120 - lunch_min)
    options = list(range(0, max_offset + 1, 5)) or [0]
    seed = (day.day.day * 11 + day.day.month * 5 + lunch_min) % len(options)
    return datetime.combine(day.day, LUNCH_WINDOW_START) + timedelta(minutes=options[seed])


def _jitter_minutes(day: AttendanceDay, slot: int) -> int:
    return PUNCH_JITTER_MINUTES[(day.day.day * 5 + slot * 11 + day.day.month) % len(PUNCH_JITTER_MINUTES)]


def _rebuild_events_for_adjusted(report: AttendanceReport) -> None:
    """Eventos = Sesiones + almuerzo 12:00–14:00 (Entrada, Salida comida, Entrada, Salida)."""
    adjusted = {emp.name for emp in report.employees if emp.adjusted_to_rol}
    if not adjusted:
        return

    kept = [event for event in (report.events or []) if event.name not in adjusted]
    for employee in report.employees:
        if employee.name not in adjusted:
            continue
        for day in employee.days:
            if not (day.clock_in and day.clock_out):
                continue
            kept.extend(_events_with_lunch(employee, day))
    kept.sort(key=lambda item: (item.name.lower(), item.stamped))
    report.events = kept


def _events_with_lunch(employee: AttendanceEmployee, day: AttendanceDay) -> list[AttendanceEvent]:
    start = day.clock_in
    end = day.clock_out
    assert start and end
    lunch = _lunch_minutes(day)
    lunch_start = _lunch_start_in_window(day, lunch)
    lunch_end = lunch_start + timedelta(minutes=lunch)
    window_end = datetime.combine(day.day, LUNCH_WINDOW_END)
    if lunch_end > window_end:
        lunch_end = window_end
        lunch_start = lunch_end - timedelta(minutes=lunch)

    entrada = start + timedelta(minutes=min(0, _jitter_minutes(day, 0)))
    salida = end + timedelta(minutes=max(0, _jitter_minutes(day, 3)))
    if entrada < start:
        entrada = start
    if salida > end:
        salida = end
    # Si la jornada no cubre la comida, ampliar salida (manteniendo entrada).
    if salida <= lunch_end:
        salida = lunch_end + timedelta(minutes=5)
        end = salida
        day.clock_out = salida
    if entrada >= lunch_start:
        entrada = min(entrada, lunch_start - timedelta(minutes=30))
        day.clock_in = entrada

    return [
        AttendanceEvent(employee.employee_id, employee.name, entrada, "Entrada", "Normal"),
        AttendanceEvent(employee.employee_id, employee.name, lunch_start, "Salida", "Normal"),
        AttendanceEvent(employee.employee_id, employee.name, lunch_end, "Entrada", "Normal"),
        AttendanceEvent(employee.employee_id, employee.name, salida, "Salida", "Normal"),
    ]


def _distribute_capped(
    days: list[AttendanceDay],
    attr: str,
    wanted: float,
    remaining: dict[int, float],
) -> float:
    if wanted <= 0 or not days:
        return 0.0

    left = wanted
    for _ in range(len(days) + 4):
        active = [day for day in days if remaining.get(id(day), 0.0) > 0.001]
        if not active or left <= 0.001:
            break

        weights = [remaining[id(day)] for day in active]
        weight_sum = sum(weights) or float(len(active))

        assigned_round = 0.0
        for index, day in enumerate(active):
            if left <= 0.001:
                break
            cap = remaining[id(day)]
            share = left if index == len(active) - 1 else round2(left * weights[index] / weight_sum)
            take = round2(min(share, cap, left))
            if take <= 0:
                continue
            setattr(day, attr, round2(getattr(day, attr) + take))
            remaining[id(day)] = round2(remaining[id(day)] - take)
            left = round2(left - take)
            assigned_round = round2(assigned_round + take)

        if assigned_round <= 0:
            break

    return round2(wanted - left)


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
        bits.append("50% 06:00-19:00")
    if day.extra_25:
        bits.append("25%")
    if day.extra_100:
        bits.append("100%")
    if bits:
        day.note = "Ajustado al rol · " + "; ".join(bits)
    elif day.clock_in and day.clock_out:
        day.note = "Jornada normal 8 h · sin extra"
    else:
        day.note = day.note or "Falta entrada o salida"
