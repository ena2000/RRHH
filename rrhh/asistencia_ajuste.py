from __future__ import annotations

from datetime import date, datetime, timedelta, time

from rrhh.asistencia import AttendanceDay, AttendanceEmployee, AttendanceEvent, AttendanceReport
from rrhh.feriados import ecuador_holidays, is_rest_day
from rrhh.models import ProcessedRol
from rrhh.money import round2
from rrhh.nombres import best_name_match
from rrhh.redistribute import DEFAULT_OVERTIME_CAP

# Con extras: entrada ~06:00 (5:45–6:20). Sin extras: oficina ~08:30 (7:50–8:20).
BASE_REGULAR_HOURS = 8.0
DAY_WINDOW_START = time(6, 0)
DAY_WINDOW_END = time(19, 0)
ENTRY_EARLIEST = time(5, 45)
ENTRY_LATEST = time(6, 20)
OFFICE_ENTRY = time(8, 30)
OFFICE_ENTRY_EARLIEST = time(7, 50)
OFFICE_ENTRY_LATEST = time(8, 20)
OFFICE_DAY_END = time(18, 0)
# Sin extras: 8 h pagadas + ~55–70 min (comida/pausas) → salida ~17:04–17:14.
OFFICE_PAD_MINUTES = (55, 60, 65, 69, 70)
# Almuerzo en minutos (varía por día).
LUNCH_MINUTES_OPTIONS = (20, 23, 25, 28, 30)
PUNCH_JITTER_MINUTES = (-5, -3, -2, 0, 2, 3, 5)
MAX_DAY_SPAN_HOURS = 13.0  # ~06:00 → 19:00
MAX_EXTRA_PER_DAY = round2(MAX_DAY_SPAN_HOURS - BASE_REGULAR_HOURS)  # 5 h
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
) -> AttendanceReport:
    """Ajusta extras al rol; sin extras → 8 h ~08:30; sin noche ni fines/feriados."""
    for employee in report.employees:
        employee.snapshot_clock_hours()

    names = [employee.name for employee in report.employees]
    year = report.year or date.today().year
    holidays = ecuador_holidays(year)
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
    - Con extras: 50% solo laborables ~06:00–19:00.
    - Sin extras: jornada oficina ~08:30–17:10 (olvido de marca / sin HE).
    - Fines de semana / feriados: sin marcaciones.
    """
    holidays = holidays or set()
    complete = [day for day in employee.days if day.clock_in and day.clock_out]
    if not complete:
        for day in employee.days:
            if day.clock_in and not day.clock_out:
                day.clock_out = day.clock_in + timedelta(hours=BASE_REGULAR_HOURS)
        complete = [day for day in employee.days if day.clock_in and day.clock_out]
    if not complete:
        return

    workdays = [day for day in complete if _is_workday(day, holidays)]
    rest_days = [day for day in complete if day not in workdays]

    for day in employee.days:
        day.extra_50 = 0.0
        day.extra_25 = 0.0
        day.extra_100 = 0.0

    remaining = {id(day): MAX_EXTRA_PER_DAY for day in workdays}

    # Todo el cupo del rol (50/25/100) se programa solo como 50%.
    wanted_50 = round2(
        (targets.get(50, 0.0) or 0.0)
        + (targets.get(25, 0.0) or 0.0)
        + (targets.get(100, 0.0) or 0.0)
    )
    schedule = SCHEDULE_EARLY if wanted_50 > 0.02 else SCHEDULE_OFFICE

    if wanted_50 > 0 and workdays:
        assigned = _distribute_capped(workdays, "extra_50", wanted_50, remaining)
        leftover = round2(wanted_50 - assigned)
        if leftover > 0.02:
            for day in workdays:
                room = round2(MAX_EXTRA_PER_DAY - day.extra_50)
                if room > 0:
                    remaining[id(day)] = round2(max(remaining.get(id(day), 0), room))
            _distribute_capped(workdays, "extra_50", leftover, remaining)

    for day in workdays:
        extras = round2(day.extra_50)
        needed = round2(min(MAX_DAY_SPAN_HOURS, BASE_REGULAR_HOURS + extras))
        _reshape_within_day_window(day, needed, schedule=schedule)
        span = day_clock_span_hours(day)
        # Sin extras: Horas total = 8 h pagadas (almuerzo no suma a "Horas total").
        if extras <= 0:
            day.regular_hours = BASE_REGULAR_HOURS
        else:
            day.regular_hours = round2(max(0.0, span - extras))
        _refresh_day_note(day)

    # Fin de semana / feriado: no se programan (sin marcaciones).
    for day in rest_days:
        day.clock_in = None
        day.clock_out = None
        day.regular_hours = 0.0
        day.extra_50 = 0.0
        day.extra_25 = 0.0
        day.extra_100 = 0.0
        day.note = "Ajustado al rol · sin jornada (fin de semana/feriado)"

    for day in employee.days:
        if day not in complete and day not in rest_days:
            day.regular_hours = 0.0
            _refresh_day_note(day)


def _is_workday(day: AttendanceDay, holidays: set[date]) -> bool:
    if day.weekday in {"Sábado", "Domingo"}:
        return False
    if is_rest_day(day.day, holidays):
        return False
    return True


def _reshape_within_day_window(
    day: AttendanceDay,
    needed_hours: float,
    *,
    schedule: str = SCHEDULE_EARLY,
) -> None:
    """Inicio/Fin el mismo día; entrada irregular; el reloj incluye almuerzo (~20–30 min)."""
    if not day.day:
        return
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
        latest = datetime.combine(day.day, DAY_WINDOW_END)
    if end > latest:
        overflow = end - latest
        start = max(earliest, start - overflow)
        end = start + timedelta(minutes=wall_minutes)
        if end > latest:
            end = latest
    day.clock_in = start
    day.clock_out = end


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


def _jitter_minutes(day: AttendanceDay, slot: int) -> int:
    return PUNCH_JITTER_MINUTES[(day.day.day * 5 + slot * 11 + day.day.month) % len(PUNCH_JITTER_MINUTES)]


def _rebuild_events_for_adjusted(report: AttendanceReport) -> None:
    """Eventos = Sesiones + almuerzo (Entrada, Salida comida, Entrada, Salida)."""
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
    paid_seconds = max(60.0, (end - start).total_seconds() - lunch * 60)
    lunch_start = start + timedelta(seconds=paid_seconds / 2) + timedelta(minutes=_jitter_minutes(day, 1))
    lunch_end = lunch_start + timedelta(minutes=lunch + _jitter_minutes(day, 2))
    entrada = start + timedelta(minutes=min(0, _jitter_minutes(day, 0)))
    salida = end + timedelta(minutes=max(0, _jitter_minutes(day, 3)))
    if entrada < start:
        entrada = start
    if salida > end:
        salida = end
    if lunch_start <= entrada + timedelta(minutes=30) or lunch_end >= salida - timedelta(minutes=5):
        lunch_start = entrada + timedelta(hours=4)
        lunch_end = lunch_start + timedelta(minutes=lunch)
    if lunch_end >= salida:
        lunch_end = salida - timedelta(minutes=1)
        lunch_start = max(entrada + timedelta(minutes=30), lunch_end - timedelta(minutes=lunch))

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
