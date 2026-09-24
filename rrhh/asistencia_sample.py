from __future__ import annotations

import calendar
import io
from datetime import date, datetime, time, timedelta
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from rrhh.asistencia import AttendanceDay, AttendanceEmployee, AttendanceReport, classify_report, combine_datetimes, weekday_name
from rrhh.feriados import ecuador_holidays, is_rest_day
from rrhh.money import round2

SAMPLE_PDF_NAME = "ASISTENCIA EJEMPLO.pdf"
SAMPLE_YEAR = 2026
SAMPLE_MONTH = 8

# Metas alineadas con los roles de ejemplo del primer análisis.
SAMPLE_TARGETS = [
    {
        "name": "BAQUE RONQUILLO HECTOR LUIS",
        "employee_id": "0912345678",
        "department": "OPERACIONES",
        "hours50": 33.50,
        "hours25": 0.0,
        "hours100": 67.50,
    },
    {
        "name": "CASTRO MENDEZ LUIS ALBERTO",
        "employee_id": "0923456789",
        "department": "OPERACIONES",
        "hours50": 20.00,
        "hours25": 0.0,
        "hours100": 55.00,
    },
    {
        "name": "PEREZ ANDRADE MARIA JOSE",
        "employee_id": "0934567890",
        "department": "ADMINISTRACIÓN",
        "hours50": 12.00,
        "hours25": 0.0,
        "hours100": 8.00,
    },
    {
        "name": "MORAN CEDEÑO JUAN CARLOS",
        "employee_id": "0945678901",
        "department": "OPERACIONES",
        "hours50": 12.00,
        "hours25": 18.00,
        "hours100": 10.00,
    },
    {
        "name": "MALATS UGALDE ERICK JOHANAN",
        "employee_id": "0951771070",
        "department": "OPERACIONES",
        "hours50": 40.00,
        "hours25": 0.0,
        "hours100": 40.00,
    },
]


def build_sample_report() -> AttendanceReport:
    holidays = ecuador_holidays(SAMPLE_YEAR)
    employees = []
    for spec in SAMPLE_TARGETS:
        days = plan_month_days(
            SAMPLE_YEAR,
            SAMPLE_MONTH,
            spec["hours50"],
            spec["hours25"],
            spec["hours100"],
            holidays,
        )
        employees.append(
            AttendanceEmployee(
                name=spec["name"],
                employee_id=spec["employee_id"],
                department=spec["department"],
                days=days,
            )
        )
    report = AttendanceReport(
        file_name=SAMPLE_PDF_NAME,
        title="REPORTE DE ASISTENCIA — AGOSTO 2026",
        company="TERMOEK TERMOENCOGIBLES Y EMPAQUES S.A.",
        period_label="01/08/2026 al 31/08/2026",
        year=SAMPLE_YEAR,
        month=SAMPLE_MONTH,
        holidays=[],
        employees=employees,
    )
    return classify_report(report, holidays)


def plan_month_days(
    year: int,
    month: int,
    hours50: float,
    hours25: float,
    hours100: float,
    holidays: set[date],
) -> list[AttendanceDay]:
    days_in_month = [
        date(year, month, day)
        for day in range(1, calendar.monthrange(year, month)[1] + 1)
    ]
    rest_days = [day for day in days_in_month if is_rest_day(day, holidays)]
    weekdays = [day for day in days_in_month if not is_rest_day(day, holidays)]

    planned: dict[date, tuple[time, time]] = {}
    remaining100 = hours100
    for day in rest_days:
        if remaining100 <= 0:
            break
        chunk = min(8.0, remaining100)
        planned[day] = (time(7, 0), _add_hours(time(7, 0), chunk))
        remaining100 = round2(remaining100 - chunk)

    remaining50 = hours50
    remaining25 = hours25
    for day in weekdays:
        take50 = min(2.0, remaining50) if remaining50 > 0 else 0.0
        take25 = min(5.0, remaining25) if remaining25 > 0 else 0.0
        if take50 <= 0 and take25 <= 0:
            planned[day] = (time(7, 0), time(17, 0))
            continue
        if take50 <= 0 and take25 > 0:
            planned[day] = (time(19, 0), _add_hours(time(19, 0), take25))
            remaining25 = round2(remaining25 - take25)
            continue
        planned[day] = (time(7, 0), _add_hours(time(17, 0), take50 + take25))
        remaining50 = round2(remaining50 - take50)
        remaining25 = round2(remaining25 - take25)

    days: list[AttendanceDay] = []
    for day in days_in_month:
        if day not in planned:
            continue
        clock_in, clock_out = planned[day]
        start, end = combine_datetimes(day, clock_in, clock_out)
        days.append(
            AttendanceDay(
                day=day,
                weekday=weekday_name(day),
                clock_in=start,
                clock_out=end,
            )
        )
    return days


def _add_hours(start: time, hours: float) -> time:
    moment = datetime.combine(date(2000, 1, 1), start) + timedelta(hours=hours)
    return moment.time()


def build_sample_pdf() -> bytes:
    report = build_sample_report()
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        leftMargin=0.45 * inch,
        rightMargin=0.45 * inch,
        topMargin=0.4 * inch,
        bottomMargin=0.4 * inch,
        title=report.title,
        author=report.company,
    )
    styles = getSampleStyleSheet()
    title = ParagraphStyle(
        "TitleEs",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=14,
        textColor=colors.HexColor("#1B4D3E"),
        spaceAfter=2,
        alignment=1,
    )
    subtitle = ParagraphStyle(
        "SubEs",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        alignment=1,
        textColor=colors.HexColor("#1C3328"),
        spaceAfter=8,
    )
    emp = ParagraphStyle(
        "EmpEs",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        textColor=colors.HexColor("#1B4D3E"),
        spaceBefore=10,
        spaceAfter=4,
    )

    story: list = [
        Paragraph(report.company, title),
        Paragraph(report.title, subtitle),
        Paragraph(f"Periodo: {report.period_label}", subtitle),
    ]

    header = ["Fecha", "Día", "Entrada", "Salida", "Horas"]
    green = colors.HexColor("#1B4D3E")
    grid = colors.HexColor("#C5D5C5")

    for employee in report.employees:
        story.append(
            Paragraph(
                f"Empleado: {employee.name}    Cédula: {employee.employee_id}    "
                f"Departamento: {employee.department}",
                emp,
            )
        )
        data = [header]
        for day in employee.days:
            out = day.clock_out.strftime("%H:%M") if day.clock_out else ""
            if day.clock_in and day.clock_out and day.clock_out.date() > day.clock_in.date():
                out = f"{out} (+1)"
            data.append(
                [
                    day.day.strftime("%d/%m/%Y"),
                    day.weekday,
                    day.clock_in.strftime("%H:%M") if day.clock_in else "",
                    out,
                    f"{day.worked_hours:.2f}",
                ]
            )
        table = Table(data, colWidths=[90, 80, 70, 80, 60], repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), green),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, grid),
                    ("ALIGN", (2, 1), (-1, -1), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ]
            )
        )
        story.append(table)
        story.append(Spacer(1, 8))

    document.build(story)
    return buffer.getvalue()


def write_sample_asistencia(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / SAMPLE_PDF_NAME
    path.write_bytes(build_sample_pdf())
    return path
