from __future__ import annotations

import io
import re
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from typing import Any

from rrhh.asistencia import (
    AttendanceDay,
    AttendanceEmployee,
    AttendanceEvent,
    AttendanceReport,
    apply_classification,
    weekday_name,
)
from rrhh.feriados import ecuador_holidays

try:
    import pdfplumber
except ImportError:  # pragma: no cover
    pdfplumber = None


DATE_RE = re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})\b")
ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
TIME_RE = re.compile(
    r"\b(\d{1,2}):(\d{2})(?:[:.](\d{2}))?\s*([ap]\.?\s*m\.?)?\b",
    re.I,
)
TIME_AMPM_RE = re.compile(
    r"\b(\d{1,2})[.:](\d{2})\s*([ap]\.?\s*m\.?)\b",
    re.I,
)
NAME_LABEL_RE = re.compile(
    r"^(?:empleado|nombre|trabajador|colaborador|operario)\s*:\s*(.+)$",
    re.I,
)
ID_LABEL_RE = re.compile(r"(?:c[eé]dula|id|codigo|c[oó]digo|n[o°]\.?)\s*:\s*([A-Z0-9\-]+)", re.I)
DEPT_LABEL_RE = re.compile(r"(?:departamento|depto|area|área)\s*:\s*(.+)$", re.I)
PERIOD_RE = re.compile(
    r"(?:periodo|per[ií]odo|desde|del)\s*:?\s*(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}).{0,20}(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4})",
    re.I,
)
MONTH_RE = re.compile(
    r"(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)\s+(\d{4})",
    re.I,
)
SKIP_NAME_RE = re.compile(
    r"(asistencia|reporte|periodo|empresa|termoek|ingreso|salida|entrada|fecha|total|pagina|página|horario)",
    re.I,
)
EVENT_LINE_RE = re.compile(
    r"(?:(?P<id1>\d+)\s+)?(?P<name>[A-Za-zÁÉÍÓÚÜÑáéíóúüñ][A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9 .'-]{1,40}?)"
    r"\s+(?P<date>\d{1,2}/\d{1,2}/\d{2,4})\s+(?P<clock>\d{1,2}:\d{2})"
    r"(?:\s+(?P<estado>Entrada|Salida))?(?:\s+(?P<tipo>Normal|Manual))?(?:\s+(?P<id2>\d+))?\s*$",
    re.I,
)
EVENT_SKIP_RE = re.compile(r"pagina|página|fecha\s*/\s*hora|reporte de eventos|tipo de registro", re.I)
MAX_SHIFT = timedelta(hours=14)
LUNCH_GAP = timedelta(hours=5)
MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}


def parse_attendance_pdf(file_name: str, data: bytes, extra_holidays: set[date] | None = None) -> AttendanceReport:
    if not data.startswith(b"%PDF"):
        raise ValueError("El archivo no es un PDF.")
    if pdfplumber is None:
        raise RuntimeError("Falta pdfplumber para leer el PDF de asistencia.")

    lines, tables, raw_text = _extract_pdf(data)
    if not raw_text.strip():
        raise ValueError(
            "El PDF no tiene texto seleccionable (parece un escaneo). "
            "Vuelve a exportarlo desde el reloj o el sistema de asistencia, no como foto."
        )

    report = AttendanceReport(
        file_name=file_name,
        title=_detect_title(raw_text),
        company=_detect_company(raw_text),
        period_label=_detect_period_label(raw_text, file_name),
        year=_detect_year(raw_text, file_name),
        month=_detect_month(raw_text, file_name),
        holidays=[],
        employees=[],
        raw_text=raw_text,
    )

    employees = []
    events: list[AttendanceEvent] = []
    parsed_events = _parse_event_report(lines, report.year, report.month)
    employees, events = parsed_events
    if _usable_days(employees) >= 3:
        report.warnings.append("Leí el reporte de eventos del reloj (entrada/salida).")
    else:
        employees = _parse_blocks(lines, report.year, report.month)
        if _usable_days(employees) < 3:
            from_tables = _parse_tables(tables, report.year, report.month)
            if _usable_days(from_tables) > _usable_days(employees):
                employees = from_tables
                report.warnings.append("Leí la asistencia desde las tablas del PDF.")
        if _usable_days(employees) < 3:
            punches = _parse_punch_log(lines, report.year, report.month)
            if _usable_days(punches) > _usable_days(employees):
                employees = punches
                report.warnings.append("Agrupé marcas de entrada/salida del PDF.")
        events = []

    if not employees:
        snippet = " ".join(raw_text.split())[:280]
        raise ValueError(
            "No encontré fechas y horas de asistencia en el PDF. "
            f"El texto empieza así: {snippet}"
        )

    report.employees = employees
    report.events = events or _events_from_employees(employees)
    holidays = ecuador_holidays(report.year) | (extra_holidays or set())
    for employee in report.employees:
        for day in employee.days:
            apply_classification(day, holidays)
    report.holidays = sorted(
        day.isoformat()
        for day in holidays
        if day.year == report.year and (not report.month or day.month == report.month)
    )
    if not any(emp.days for emp in employees):
        report.warnings.append("Encontré nombres, pero casi no hay marcas de entrada/salida.")
    return report


def _extract_pdf(data: bytes) -> tuple[list[str], list[list[list[str]]], str]:
    lines: list[str] = []
    tables: list[list[list[str]]] = []
    chunks: list[str] = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            chunks.append(text)
            for line in text.splitlines():
                cleaned = _clean(line)
                if cleaned:
                    lines.append(cleaned)
            extracted = page.extract_tables() or []
            for table in extracted:
                rows = [[_clean(cell or "") for cell in row] for row in table if row]
                if rows:
                    tables.append(rows)
    return lines, tables, "\n".join(chunks)


def _parse_blocks(lines: list[str], year: int, month: int) -> list[AttendanceEmployee]:
    employees: list[AttendanceEmployee] = []
    current: AttendanceEmployee | None = None
    seen_days: dict[str, set[date]] = defaultdict(set)

    for line in lines:
        name_hit = NAME_LABEL_RE.match(line)
        if name_hit:
            name = _clean_person_name(name_hit.group(1))
            if name:
                current = _get_or_create(employees, name)
            continue
        if current:
            id_hit = ID_LABEL_RE.search(line)
            if id_hit and not current.employee_id:
                current.employee_id = id_hit.group(1)
            dept_hit = DEPT_LABEL_RE.search(line)
            if dept_hit and not current.department:
                current.department = dept_hit.group(1).strip()

        parsed = _row_from_line(line, year, month)
        if not parsed:
            maybe_name = _looks_like_name_line(line)
            if maybe_name:
                current = _get_or_create(employees, maybe_name)
            continue
        if current is None:
            continue
        if parsed.day in seen_days[current.name]:
            continue
        seen_days[current.name].add(parsed.day)
        current.days.append(parsed)
    return [emp for emp in employees if emp.days]


def _parse_tables(tables: list[list[list[str]]], year: int, month: int) -> list[AttendanceEmployee]:
    employees: list[AttendanceEmployee] = []
    current: AttendanceEmployee | None = None
    for table in tables:
        for row in table:
            joined = " ".join(cell for cell in row if cell)
            name_hit = NAME_LABEL_RE.match(joined)
            if name_hit:
                name = _clean_person_name(name_hit.group(1))
                if name:
                    current = _get_or_create(employees, name)
                continue
            name_cell = next((cell for cell in row if _looks_like_name_line(cell)), "")
            if name_cell and not DATE_RE.search(name_cell) and not TIME_RE.search(name_cell):
                current = _get_or_create(employees, _clean_person_name(name_cell))
            parsed = _row_from_line(joined, year, month)
            if parsed and current:
                if parsed.day not in {day.day for day in current.days}:
                    current.days.append(parsed)
    return [emp for emp in employees if emp.days]


def _parse_event_report(lines: list[str], year: int, month: int) -> tuple[list[AttendanceEmployee], list[AttendanceEvent]]:
    punches: dict[str, list[tuple[datetime, str]]] = defaultdict(list)
    ids: dict[str, str] = {}
    events: list[AttendanceEvent] = []
    for line in lines:
        cleaned = _clean(line)
        if not cleaned or EVENT_SKIP_RE.search(cleaned):
            continue
        match = EVENT_LINE_RE.search(cleaned)
        if not match:
            continue
        day = _first_date(match.group("date"), year, month)
        times = _times_in(match.group("clock"))
        name = _clean_event_name(match.group("name"))
        emp_id = match.group("id1") or match.group("id2") or ""
        estado = (match.group("estado") or "").strip()
        tipo = (match.group("tipo") or "Normal").strip() or "Normal"
        if not day or not times or not name:
            continue
        stamp = datetime.combine(day, times[0])
        punches[name].append((stamp, emp_id))
        if emp_id:
            ids[name] = emp_id
        events.append(
            AttendanceEvent(
                employee_id=emp_id or ids.get(name, ""),
                name=name,
                stamped=stamp,
                estado=estado.title() if estado else "",
                tipo=tipo.title() if tipo else "Normal",
            )
        )

    employees: list[AttendanceEmployee] = []
    for name, stamps in punches.items():
        unique: list[datetime] = []
        for stamp, _emp_id in sorted(stamps):
            if unique and stamp - unique[-1] <= timedelta(minutes=2):
                continue
            unique.append(stamp)
        employee = AttendanceEmployee(name=name, employee_id=ids.get(name, ""))
        for clock_in, clock_out in _pair_shift_times(unique):
            employee.days.append(
                AttendanceDay(
                    day=clock_in.date(),
                    weekday=weekday_name(clock_in.date()),
                    clock_in=clock_in,
                    clock_out=clock_out,
                    raw=clock_in.strftime("%d/%m/%Y %H:%M")
                    + (f" → {clock_out.strftime('%d/%m/%Y %H:%M')}" if clock_out else ""),
                    note="" if clock_out else "Solo hay una marca en ese turno",
                )
            )
        if employee.days:
            employees.append(employee)
    # Mantener el orden del PDF / Excel del reloj (no ordenar por nombre).
    return employees, events


def _events_from_employees(employees: list[AttendanceEmployee]) -> list[AttendanceEvent]:
    events: list[AttendanceEvent] = []
    for employee in employees:
        for day in employee.days:
            if day.clock_in:
                events.append(
                    AttendanceEvent(
                        employee_id=employee.employee_id,
                        name=employee.name,
                        stamped=day.clock_in,
                        estado="Entrada",
                        tipo="Normal",
                    )
                )
            if day.clock_out:
                events.append(
                    AttendanceEvent(
                        employee_id=employee.employee_id,
                        name=employee.name,
                        stamped=day.clock_out,
                        estado="Salida",
                        tipo="Normal",
                    )
                )
    events.sort(key=lambda item: (item.name.lower(), item.stamped))
    return events


def _pair_shift_times(stamps: list[datetime]) -> list[tuple[datetime, datetime | None]]:
    if not stamps:
        return []
    clusters: list[list[datetime]] = [[stamps[0]]]
    for stamp in stamps[1:]:
        if _same_shift(clusters[-1], stamp):
            clusters[-1].append(stamp)
        else:
            clusters.append([stamp])
    pairs: list[tuple[datetime, datetime | None]] = []
    for cluster in clusters:
        clock_in = cluster[0]
        clock_out = cluster[-1] if len(cluster) > 1 else None
        pairs.append((clock_in, clock_out))
    return pairs


def _same_shift(cluster: list[datetime], nxt: datetime) -> bool:
    """Une marcas del mismo turno.

    El reloj a menudo marca todo como Entrada y deja huecos de almuerzo > 5 h
    (ej. 06:27 → 14:31 el mismo día). En el mismo día calendario se agrupan
    primera→última, salvo mañana + noche (>=18:00) que abre turno nocturno.
    """
    start = cluster[0]
    prev = cluster[-1]
    if nxt - start > MAX_SHIFT:
        return False

    # Mismo día: una jornada (entrada, almuerzo, salida), aunque el hueco sea largo.
    if nxt.date() == start.date():
        if start.time() < time(14, 0) and nxt.time() >= time(18, 0):
            return False
        return True

    gap = nxt - prev
    overnight = (
        prev.time() >= time(17, 0)
        and nxt.time() <= time(8, 0)
        and (nxt.date() - prev.date()).days == 1
        and gap <= MAX_SHIFT
    )
    return overnight


def _clean_event_name(value: str) -> str:
    text = _clean(value)
    text = re.sub(r"\b(?:normal|entrada|salida|manual)\b", " ", text, flags=re.I)
    # No quitar dígitos: en el reloj el nombre a veces trae el ID (ej. "nataliacox 57").
    text = re.sub(r"\s+", " ", text).strip(" -:")
    if len(text) < 3 or EVENT_SKIP_RE.search(text):
        return ""
    return text


def _parse_punch_log(lines: list[str], year: int, month: int) -> list[AttendanceEmployee]:
    punches: dict[str, dict[date, list[time]]] = defaultdict(lambda: defaultdict(list))
    last_name = ""
    for line in lines:
        name_hit = NAME_LABEL_RE.match(line)
        if name_hit:
            last_name = _clean_person_name(name_hit.group(1))
            continue
        maybe_name = _looks_like_name_line(line)
        if maybe_name and not DATE_RE.search(line):
            last_name = maybe_name
        day = _first_date(line, year, month)
        times = _times_in(line)
        if not day or not times:
            continue
        name = _name_from_punch_line(line) or last_name
        if not name:
            continue
        punches[name][day].extend(times)

    employees: list[AttendanceEmployee] = []
    for name, days in punches.items():
        employee = AttendanceEmployee(name=name)
        for day, marks in sorted(days.items()):
            marks = sorted(set(marks))
            clock_in = datetime.combine(day, marks[0]) if marks else None
            clock_out = datetime.combine(day, marks[-1]) if len(marks) > 1 else None
            employee.days.append(
                AttendanceDay(
                    day=day,
                    weekday=weekday_name(day),
                    clock_in=clock_in,
                    clock_out=clock_out,
                    raw=" ".join(mark.strftime("%H:%M") for mark in marks),
                    note="" if clock_out else "Solo hay una marca ese día",
                )
            )
        employees.append(employee)
    return employees


def _row_from_line(line: str, year: int, month: int) -> AttendanceDay | None:
    day = _first_date(line, year, month)
    if not day:
        return None
    if re.search(r"periodo|del\s+\d|al\s+\d", line, re.I) and line.lower().count("20") >= 1 and "empleado" not in line.lower():
        if not TIME_RE.search(line):
            return None
    times = _times_in(line)
    if not times:
        return None
    clock_in = datetime.combine(day, times[0])
    clock_out = datetime.combine(day, times[-1]) if len(times) > 1 else None
    return AttendanceDay(
        day=day,
        weekday=weekday_name(day),
        clock_in=clock_in,
        clock_out=clock_out,
        raw=line,
        note="" if clock_out else "Solo hay una marca ese día",
    )


def _first_date(text: str, year: int, month: int) -> date | None:
    iso = ISO_DATE_RE.search(text)
    if iso:
        return date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
    match = DATE_RE.search(text)
    if not match:
        return None
    day_n, month_n, year_n = int(match.group(1)), int(match.group(2)), int(match.group(3))
    if year_n < 100:
        year_n += 2000
    # PDF ecuatoriano: dd/mm/aaaa. Si el primer número > 12, seguro es día.
    if day_n > 12:
        return date(year_n, month_n, day_n)
    if month_n > 12:
        return date(year_n, day_n, month_n)
    if month and month_n == month:
        return date(year_n, month_n, day_n)
    if month and day_n == month and month_n <= 12:
        # ambiguo, preferir dd/mm
        return date(year_n, month_n, day_n)
    return date(year_n, month_n, day_n)


def _times_in(text: str) -> list[time]:
    found: list[time] = []
    seen: set[int] = set()
    for match in list(TIME_RE.finditer(text)) + list(TIME_AMPM_RE.finditer(text)):
        start = match.start()
        if start in seen:
            continue
        seen.add(start)
        hour = int(match.group(1))
        minute = int(match.group(2))
        ampm = match.groupdict().get("ampm") if match.re.groupindex else None
        if ampm is None:
            if match.re is TIME_AMPM_RE:
                ampm = match.group(3)
            else:
                ampm = match.group(4) if match.lastindex and match.lastindex >= 4 else ""
        ampm = (ampm or "").lower().replace(".", "").replace(" ", "")
        if hour > 23 or minute > 59:
            continue
        if ampm.startswith("p") and hour < 12:
            hour += 12
        if ampm.startswith("a") and hour == 12:
            hour = 0
        found.append(time(hour, minute))
    return found


def _looks_like_name_line(line: str) -> str:
    cleaned = _clean_person_name(line)
    if not cleaned or DATE_RE.search(line) or TIME_RE.search(line):
        return ""
    if SKIP_NAME_RE.search(cleaned):
        return ""
    words = cleaned.split()
    if len(words) < 2 or len(words) > 6:
        return ""
    if not all(word.isalpha() or word in {"Y", "DE", "DEL", "LA"} for word in words):
        return ""
    if sum(1 for word in words if word == word.upper() or word.istitle()) < 2:
        return ""
    return cleaned


def _name_from_punch_line(line: str) -> str:
    without_dates = DATE_RE.sub(" ", line)
    without_times = TIME_RE.sub(" ", without_dates)
    without_ids = re.sub(r"\b\d{5,}\b", " ", without_times)
    return _looks_like_name_line(without_ids)


def _clean_person_name(value: str) -> str:
    text = _clean(value)
    text = re.sub(r"\s{2,}", " ", text)
    text = re.split(r"\s{2,}|\t|  cedula|  departamento|  depto", text, maxsplit=1, flags=re.I)[0]
    text = re.sub(r"[0-9].*$", "", text).strip(" :-")
    return text.strip()


def _get_or_create(employees: list[AttendanceEmployee], name: str) -> AttendanceEmployee:
    for employee in employees:
        if employee.name == name:
            return employee
    employee = AttendanceEmployee(name=name)
    employees.append(employee)
    return employee


def _usable_days(employees: list[AttendanceEmployee]) -> int:
    return sum(1 for emp in employees for day in emp.days if day.clock_in and day.clock_out)


def _clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _detect_company(text: str) -> str:
    for line in text.splitlines():
        cleaned = _clean(line)
        if "termoek" in cleaned.lower() or "termoencogibles" in cleaned.lower():
            return cleaned
    return "TERMOEK TERMOENCOGIBLES Y EMPAQUES S.A."


def _detect_title(text: str) -> str:
    for line in text.splitlines():
        cleaned = _clean(line)
        if re.search(r"asistencia|reporte de eventos", cleaned, re.I):
            return cleaned
    return "REPORTE DE ASISTENCIA"


def _detect_period_label(text: str, file_name: str) -> str:
    period = PERIOD_RE.search(text)
    if period:
        return f"{period.group(1)} al {period.group(2)}"
    month = MONTH_RE.search(text) or MONTH_RE.search(file_name)
    if month:
        return f"{month.group(1).title()} {month.group(2)}"
    return file_name


def _detect_year(text: str, file_name: str) -> int:
    month = MONTH_RE.search(text) or MONTH_RE.search(file_name)
    if month:
        return int(month.group(2))
    years = [int(hit) for hit in re.findall(r"\b(20\d{2})\b", text + " " + file_name)]
    return years[0] if years else date.today().year


def _detect_month(text: str, file_name: str) -> int:
    month = MONTH_RE.search(text) or MONTH_RE.search(file_name)
    if month:
        return MONTHS[month.group(1).lower()]
    return 0
