from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any

from rrhh.feriados import ecuador_holidays, is_rest_day
from rrhh.models import ProcessedRol
from rrhh.money import round2
from rrhh.nombres import best_name_match

WORKDAY_END = time(17, 0)
NIGHT_START = time(19, 0)
NIGHT_END = time(6, 0)
HOUR_TOLERANCE = 0.25


@dataclass
class AttendanceEvent:
    employee_id: str
    name: str
    stamped: datetime
    estado: str = ""
    tipo: str = "Normal"

    def to_dict(self) -> dict[str, Any]:
        return {
            "employeeId": self.employee_id,
            "name": self.name,
            "fechaHora": self.stamped.strftime("%d/%m/%Y %H:%M"),
            "estado": self.estado,
            "tipo": self.tipo,
        }


@dataclass
class AttendanceDay:
    day: date
    weekday: str
    clock_in: datetime | None
    clock_out: datetime | None
    regular_hours: float = 0.0
    extra_50: float = 0.0
    extra_25: float = 0.0
    extra_100: float = 0.0
    note: str = ""
    raw: str = ""

    @property
    def worked_hours(self) -> float:
        return round2(self.regular_hours + self.extra_50 + self.extra_25 + self.extra_100)

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.day.isoformat(),
            "weekday": self.weekday,
            "clockIn": self.clock_in.strftime("%H:%M") if self.clock_in else "",
            "clockOut": self.clock_out.strftime("%H:%M") if self.clock_out else "",
            "overnight": bool(self.clock_in and self.clock_out and self.clock_out.date() > self.clock_in.date()),
            "regularHours": self.regular_hours,
            "extra50": self.extra_50,
            "extra25": self.extra_25,
            "extra100": self.extra_100,
            "workedHours": self.worked_hours,
            "note": self.note,
        }


@dataclass
class AttendanceEmployee:
    name: str
    employee_id: str = ""
    department: str = ""
    days: list[AttendanceDay] = field(default_factory=list)
    clock_extra_50: float | None = None
    clock_extra_25: float | None = None
    clock_extra_100: float | None = None
    adjusted_to_rol: bool = False
    rol_name: str = ""

    @property
    def extra_50(self) -> float:
        return round2(sum(day.extra_50 for day in self.days))

    @property
    def extra_25(self) -> float:
        return round2(sum(day.extra_25 for day in self.days))

    @property
    def extra_100(self) -> float:
        return round2(sum(day.extra_100 for day in self.days))

    @property
    def regular_hours(self) -> float:
        return round2(sum(day.regular_hours for day in self.days))

    def hours_for(self, percent: int) -> float:
        if percent == 50:
            return self.extra_50
        if percent == 25:
            return self.extra_25
        if percent == 100:
            return self.extra_100
        return 0.0

    def snapshot_clock_hours(self) -> None:
        if self.clock_extra_50 is not None:
            return
        self.clock_extra_50 = self.extra_50
        self.clock_extra_25 = self.extra_25
        self.clock_extra_100 = self.extra_100

    def to_dict(self) -> dict[str, Any]:
        extra_total = round2(self.extra_50 + self.extra_25 + self.extra_100)
        return {
            "name": self.name,
            "employeeId": self.employee_id,
            "department": self.department,
            "regularHours": self.regular_hours,
            "extra50": self.extra_50,
            "extra25": self.extra_25,
            "extra100": self.extra_100,
            "clockExtra50": self.clock_extra_50,
            "clockExtra25": self.clock_extra_25,
            "clockExtra100": self.clock_extra_100,
            "extraTotal": extra_total,
            "adjustedToRol": self.adjusted_to_rol,
            "rolName": self.rol_name,
            "days": [day.to_dict() for day in self.days],
        }


@dataclass
class RateCompare:
    percent: int
    payroll_hours: float
    attendance_hours: float
    payroll_amount: float
    delta_hours: float
    coincides: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EmployeeReconcile:
    employee_name: str
    attendance_name: str | None
    rates: list[RateCompare]
    coincides: bool
    note: str
    has_payroll_overtime: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "employeeName": self.employee_name,
            "attendanceName": self.attendance_name,
            "coincides": self.coincides,
            "note": self.note,
            "hasPayrollOvertime": self.has_payroll_overtime,
            "rates": [rate.to_dict() for rate in self.rates],
        }


@dataclass
class AttendanceReport:
    file_name: str
    title: str
    company: str
    period_label: str
    year: int
    month: int
    holidays: list[str]
    employees: list[AttendanceEmployee]
    warnings: list[str] = field(default_factory=list)
    raw_text: str = ""
    modified: bool = False
    events: list[AttendanceEvent] = field(default_factory=list)

    def to_preview(self, reconcile: list[EmployeeReconcile] | None = None) -> dict[str, Any]:
        matched = [row for row in (reconcile or []) if row.has_payroll_overtime]
        return {
            "fileName": self.file_name,
            "title": self.title,
            "company": self.company,
            "periodLabel": self.period_label,
            "year": self.year,
            "month": self.month,
            "holidays": self.holidays,
            "warnings": self.warnings,
            "modified": self.modified,
            "employeeCount": len(self.employees),
            "overtimeCount": len(
                [emp for emp in self.employees if emp.extra_50 or emp.extra_25 or emp.extra_100]
            ),
            "matchCount": len([row for row in matched if row.coincides]),
            "mismatchCount": len([row for row in matched if not row.coincides]),
            "employees": [emp.to_dict() for emp in self.employees],
            "reconcile": [row.to_dict() for row in (reconcile or [])],
        }


WEEKDAYS_ES = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def weekday_name(day: date) -> str:
    return WEEKDAYS_ES[day.weekday()]


def classify_shift(
    clock_in: datetime,
    clock_out: datetime,
    holidays: set[date],
) -> dict[str, float]:
    hours = {"regular": 0.0, 50: 0.0, 25: 0.0, 100: 0.0}
    if clock_out <= clock_in:
        return hours

    cursor = clock_in
    while cursor < clock_out:
        nxt = min(clock_out, _next_boundary(cursor))
        segment = (nxt - cursor).total_seconds() / 3600.0
        bucket = _bucket_for(cursor, holidays)
        hours[bucket] += segment
        cursor = nxt

    return {key: round2(value) for key, value in hours.items()}


def _next_boundary(moment: datetime) -> datetime:
    candidates: list[datetime] = []
    for mark in (NIGHT_END, WORKDAY_END, NIGHT_START):
        point = moment.replace(hour=mark.hour, minute=mark.minute, second=0, microsecond=0)
        if point > moment:
            candidates.append(point)
    midnight = moment.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    candidates.append(midnight)
    return min(candidates)


def _bucket_for(moment: datetime, holidays: set[date]) -> str | int:
    if is_rest_day(moment.date(), holidays):
        return 100
    clock = moment.time()
    if clock >= NIGHT_START or clock < NIGHT_END:
        return 25
    if clock >= WORKDAY_END:
        return 50
    return "regular"


def apply_classification(day: AttendanceDay, holidays: set[date]) -> AttendanceDay:
    if not day.clock_in or not day.clock_out:
        day.note = day.note or "Falta entrada o salida"
        return day
    if day.clock_out <= day.clock_in:
        day.clock_out = day.clock_out + timedelta(days=1)
        day.note = "Salida al día siguiente (se quedó de noche)"

    split = classify_shift(day.clock_in, day.clock_out, holidays)
    day.regular_hours = split["regular"]
    day.extra_50 = split[50]
    day.extra_25 = split[25]
    day.extra_100 = split[100]
    reasons: list[str] = []
    if day.extra_50:
        reasons.append("extra después de las 17:00")
    if day.extra_25:
        reasons.append("se quedó de noche")
    if day.extra_100:
        reasons.append("fin de semana o feriado")
    if reasons and not day.note:
        day.note = "; ".join(reasons)
    return day


def classify_report(report: AttendanceReport, extra_holidays: set[date] | None = None) -> AttendanceReport:
    year = report.year or (report.employees[0].days[0].day.year if report.employees and report.employees[0].days else date.today().year)
    holidays = ecuador_holidays(year) | (extra_holidays or set())
    report.holidays = sorted(day.isoformat() for day in holidays if day.year == year and (not report.month or day.month == report.month))
    for employee in report.employees:
        for day in employee.days:
            apply_classification(day, holidays)
    return report


def payroll_overtime_hours(rol: ProcessedRol, *, adjusted: bool = True) -> dict[int, dict[str, float]]:
    lines = rol.adjusted.adjusted_lines if adjusted else rol.adjusted.original_lines
    totals: dict[int, dict[str, float]] = {}
    for line in lines:
        if line.kind != "horas_extra_detalle" or not line.percent:
            continue
        bucket = totals.setdefault(int(line.percent), {"hours": 0.0, "amount": 0.0})
        bucket["hours"] = round2(bucket["hours"] + (line.hours or 0))
        bucket["amount"] = round2(bucket["amount"] + line.amount)
    return totals


def reconcile_with_roles(
    report: AttendanceReport,
    roles: list[ProcessedRol],
) -> list[EmployeeReconcile]:
    attendance_names = [emp.name for emp in report.employees]
    rows: list[EmployeeReconcile] = []

    for rol in roles:
        if rol.error:
            continue
        payroll = payroll_overtime_hours(rol)
        has_overtime = any(value["hours"] > 0 for value in payroll.values())
        matched = best_name_match(rol.employee_name, attendance_names)
        employee = next((emp for emp in report.employees if emp.name == matched), None) if matched else None

        percents = sorted(set(payroll) | {25, 50, 100})
        rates: list[RateCompare] = []
        for percent in percents:
            pay = payroll.get(percent, {"hours": 0.0, "amount": 0.0})
            att = employee.hours_for(percent) if employee else 0.0
            if pay["hours"] == 0 and att == 0:
                continue
            delta = round2(att - pay["hours"])
            rates.append(
                RateCompare(
                    percent=percent,
                    payroll_hours=pay["hours"],
                    attendance_hours=att,
                    payroll_amount=pay["amount"],
                    delta_hours=delta,
                    coincides=abs(delta) <= HOUR_TOLERANCE,
                )
            )

        if not has_overtime and not (employee and (employee.extra_50 or employee.extra_25 or employee.extra_100)):
            continue

        if not matched:
            note = "Este operario tiene extras en el rol, pero no aparece en la asistencia."
            coincides = False
        elif not rates:
            note = "No hay horas extra en el rol ni en la asistencia."
            coincides = True
        elif all(rate.coincides for rate in rates):
            extra_total = round2(sum(rate.attendance_hours for rate in rates))
            note = (
                f"La asistencia coincide con el rol: "
                f"{extra_total:.2f} h extra al 50%, 25% y 100%."
            )
            coincides = True
        else:
            parts = []
            for rate in rates:
                if rate.coincides:
                    continue
                parts.append(
                    f"{rate.percent}%: rol {rate.payroll_hours:.2f} h vs asistencia {rate.attendance_hours:.2f} h"
                )
            note = "No coincide. " + "; ".join(parts)
            coincides = False

        rows.append(
            EmployeeReconcile(
                employee_name=rol.employee_name,
                attendance_name=matched,
                rates=rates,
                coincides=coincides,
                note=note,
                has_payroll_overtime=has_overtime,
            )
        )

    attendance_only = []
    matched_attendance = {row.attendance_name for row in rows if row.attendance_name}
    for employee in report.employees:
        if employee.name in matched_attendance:
            continue
        if not (employee.extra_50 or employee.extra_25 or employee.extra_100):
            continue
        attendance_only.append(
            EmployeeReconcile(
                employee_name=employee.name,
                attendance_name=employee.name,
                rates=[
                    RateCompare(
                        percent=percent,
                        payroll_hours=0,
                        attendance_hours=employee.hours_for(percent),
                        payroll_amount=0,
                        delta_hours=employee.hours_for(percent),
                        coincides=True,
                    )
                    for percent in (50, 25, 100)
                    if employee.hours_for(percent)
                ],
                coincides=True,
                note="Sin rol en este lote: no se ajusta; se deja la asistencia del reloj.",
                has_payroll_overtime=False,
            )
        )
    return rows + attendance_only


def combine_datetimes(day: date, clock_in: time, clock_out: time) -> tuple[datetime, datetime]:
    start = datetime.combine(day, clock_in)
    end = datetime.combine(day, clock_out)
    if end <= start:
        end += timedelta(days=1)
    return start, end
