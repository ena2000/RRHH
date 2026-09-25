from __future__ import annotations

import io
import re
import unicodedata
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from rrhh.asistencia import AttendanceEmployee, AttendanceEvent, AttendanceReport, EmployeeReconcile
from rrhh.export_zip import unique_name
from rrhh.nombres import names_match

# Mismo estilo que ASISTENCIA AGOSTO 2026.xlsx (export del reloj).
HEADER_FONT = Font(bold=True)
BODY_FONT = Font(name="Calibri", size=11)
TITLE_FONT = Font(name="Calibri", bold=True, size=12)
THIN = Border(
    left=Side(style="thin", color="B0B0B0"),
    right=Side(style="thin", color="B0B0B0"),
    top=Side(style="thin", color="B0B0B0"),
    bottom=Side(style="thin", color="B0B0B0"),
)
HEADER_FILL = PatternFill("solid", fgColor="D9E2F3")
OK_FILL = PatternFill("solid", fgColor="E7F4EC")
BAD_FILL = PatternFill("solid", fgColor="FDE8E6")


def build_attendance_workbook(report: AttendanceReport, reconcile: list[EmployeeReconcile] | None = None) -> bytes:
    workbook = Workbook()

    eventos = workbook.active
    eventos.title = "Eventos"
    _write_eventos_sheet(eventos, report)

    sesiones = workbook.create_sheet("Sesiones")
    _write_sesiones_sheet(sesiones, report)

    resumen = workbook.create_sheet("Resumen recargos")
    _write_resumen_sheet(resumen, report)

    if reconcile:
        cruce = workbook.create_sheet("Cruce con roles")
        _write_reconcile_sheet(cruce, report, reconcile)

    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_one_employee_workbook(
    report: AttendanceReport,
    employee: AttendanceEmployee,
    reconcile: list[EmployeeReconcile] | None = None,
) -> bytes:
    events = [
        event
        for event in (report.events or [])
        if names_match(event.name, employee.name)
    ]
    mini = AttendanceReport(
        file_name=report.file_name,
        title=f"{report.title or 'ASISTENCIA'} — {employee.name}",
        company=report.company,
        period_label=report.period_label,
        year=report.year,
        month=report.month,
        holidays=report.holidays,
        employees=[employee],
        warnings=report.warnings,
        modified=report.modified,
        events=events,
    )
    rows = [
        row
        for row in (reconcile or [])
        if (row.attendance_name and names_match(row.attendance_name, employee.name))
        or names_match(row.employee_name, employee.name)
    ]
    return build_attendance_workbook(mini, rows)


def employee_export_name(report_file_name: str, employee_name: str) -> str:
    stem = report_file_name.rsplit(".", 1)[0].strip() or "Asistencia"
    stem = re.sub(r"\s*MODIFICADO$", "", stem, flags=re.I).strip()
    return f"{stem} - {_ascii_name(employee_name)}.xlsx"


def _ascii_name(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value)
    plain = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    plain = re.sub(r"[^\w\s\-]", "", plain)
    return re.sub(r"\s+", " ", plain).strip() or "Operario"


def build_employees_zip(
    report: AttendanceReport,
    reconcile: list[EmployeeReconcile] | None = None,
) -> bytes:
    buffer = io.BytesIO()
    used: dict[str, int] = {}
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for employee in report.employees:
            name = unique_name(employee_export_name(report.file_name, employee.name), used)
            archive.writestr(name, build_one_employee_workbook(report, employee, reconcile))
    return buffer.getvalue()


def attendance_export_name(file_name: str, modified: bool = True) -> str:
    stem = file_name.rsplit(".", 1)[0].strip() or "Asistencia"
    stem = re.sub(r"\s*MODIFICADO$", "", stem, flags=re.I).strip()
    if modified:
        return f"{stem} MODIFICADO.xlsx"
    return f"{stem}.xlsx"


def _write_plain_header(sheet: Worksheet, headers: list[str]) -> None:
    for col, header in enumerate(headers, start=1):
        cell = sheet.cell(1, col, header)
        cell.font = HEADER_FONT


def _write_eventos_sheet(sheet: Worksheet, report: AttendanceReport) -> None:
    _write_plain_header(sheet, ["ID", "Nombre", "Fecha / Hora", "Estado", "Tipo de Registro"])

    events = report.events or _fallback_events(report.employees)
    for row, event in enumerate(events, start=2):
        values = [
            str(event.employee_id) if event.employee_id not in (None, "") else "",
            event.name,
            event.stamped.strftime("%d/%m/%Y %H:%M"),
            event.estado or "",
            event.tipo or "Normal",
        ]
        for col, value in enumerate(values, start=1):
            cell = sheet.cell(row, col, value)
            cell.font = BODY_FONT

    for index in range(1, 6):
        sheet.column_dimensions[get_column_letter(index)].width = 22


def _write_sesiones_sheet(sheet: Worksheet, report: AttendanceReport) -> None:
    _write_plain_header(
        sheet,
        [
            "ID",
            "Nombre",
            "Inicio",
            "Fin",
            "Horas total",
            "Horas 50%",
            "Horas 25%",
            "Horas 100%",
            "Turno noche",
        ],
    )

    row = 2
    for employee in report.employees:
        for day in employee.days:
            if not day.clock_in or not day.clock_out:
                continue
            overnight = bool(day.clock_out.date() > day.clock_in.date()) or day.extra_25 > 0
            values = [
                str(employee.employee_id) if employee.employee_id not in (None, "") else "",
                employee.name,
                day.clock_in.strftime("%d/%m/%Y %H:%M"),
                day.clock_out.strftime("%d/%m/%Y %H:%M"),
                day.worked_hours,
                day.extra_50,
                day.extra_25,
                day.extra_100,
                "Sí" if overnight else "No",
            ]
            for col, value in enumerate(values, start=1):
                cell = sheet.cell(row, col, value)
                cell.font = BODY_FONT
            row += 1


def _write_resumen_sheet(sheet: Worksheet, report: AttendanceReport) -> None:
    _write_plain_header(
        sheet,
        [
            "ID",
            "Nombre",
            "Sesiones",
            "Horas total",
            "Horas 50%",
            "Horas 25%",
            "Horas 100%",
        ],
    )

    employees = sorted(report.employees, key=lambda emp: emp.name.lower())
    for row, employee in enumerate(employees, start=2):
        sessions = sum(1 for day in employee.days if day.clock_in and day.clock_out)
        values = [
            str(employee.employee_id) if employee.employee_id not in (None, "") else "",
            employee.name,
            sessions,
            employee.regular_hours + employee.extra_50 + employee.extra_25 + employee.extra_100,
            employee.extra_50,
            employee.extra_25,
            employee.extra_100,
        ]
        for col, value in enumerate(values, start=1):
            cell = sheet.cell(row, col, value)
            cell.font = BODY_FONT


def _write_reconcile_sheet(
    sheet: Worksheet,
    report: AttendanceReport,
    reconcile: list[EmployeeReconcile],
) -> None:
    sheet["A1"] = "Cruce de horas extra: roles de pago vs asistencia"
    sheet["A1"].font = TITLE_FONT
    sheet["A2"] = (
        "La asistencia copia las horas extra del rol ya ajustado al 50%, 25% y 100%. "
        "Tolerancia: 0,25 h."
    )
    sheet["A2"].font = BODY_FONT
    sheet.merge_cells("A2:L2")

    headers = [
        "Operario (rol)",
        "En asistencia",
        "¿Coincide?",
        "50% rol",
        "50% asistencia",
        "Dif. 50%",
        "25% rol",
        "25% asistencia",
        "Dif. 25%",
        "100% rol",
        "100% asistencia",
        "Dif. 100%",
        "Observación",
    ]
    for col, header in enumerate(headers, start=1):
        cell = sheet.cell(4, col, header)
        cell.fill = HEADER_FILL
        cell.font = Font(name="Calibri", bold=True, size=10)
        cell.border = THIN
        cell.alignment = Alignment(wrap_text=True, horizontal="center")

    if not reconcile:
        sheet.cell(5, 1, "Procesa primero los roles del mes y vuelve a subir este PDF para cruzar.").font = BODY_FONT
    else:
        for index, row in enumerate(reconcile):
            excel_row = 5 + index
            rate_map = {rate.percent: rate for rate in row.rates}
            values = [
                row.employee_name,
                row.attendance_name or "No aparece",
                _coincide_label(row),
                *_rate_triplet(rate_map.get(50)),
                *_rate_triplet(rate_map.get(25)),
                *_rate_triplet(rate_map.get(100)),
                row.note,
            ]
            if not row.has_payroll_overtime:
                fill = PatternFill("solid", fgColor="F5F5F5")
            else:
                fill = OK_FILL if row.coincides else BAD_FILL
            for col, value in enumerate(values, start=1):
                cell = sheet.cell(excel_row, col, value)
                cell.font = BODY_FONT
                cell.border = THIN
                cell.fill = fill

    sheet.row_dimensions[4].height = 30
    widths = [34, 28, 12, 11, 14, 11, 11, 14, 11, 11, 14, 11, 64]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width


def _rate_triplet(rate) -> tuple[float, float, float]:
    if not rate:
        return 0.0, 0.0, 0.0
    return rate.payroll_hours, rate.attendance_hours, rate.delta_hours


def _coincide_label(row: EmployeeReconcile) -> str:
    if not row.has_payroll_overtime:
        return "Sin rol"
    return "Sí" if row.coincides else "No"


def _fallback_events(employees: list[AttendanceEmployee]) -> list[AttendanceEvent]:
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
