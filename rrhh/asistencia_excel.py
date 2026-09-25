from __future__ import annotations

import io
import math
import re
import unicodedata
from datetime import datetime
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.page import PageMargins
from openpyxl.worksheet.worksheet import Worksheet

from rrhh.asistencia import AttendanceEmployee, AttendanceEvent, AttendanceReport, EmployeeReconcile
from rrhh.export_zip import unique_name
from rrhh.nombres import names_match

# Estilo del Excel del reloj (Downloads) + título/pie del PDF "Reporte de Eventos".
FONT_NAME = "Tahoma"
BODY_SIZE = 9.5
TITLE_SIZE = 20
ROWS_PER_PAGE = 38  # aprox. filas de datos visibles por página del PDF

THIN_SIDE = Side(style="thin", color="000000")
THICK_SIDE = Side(style="medium", color="000000")
THIN = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)
HEADER_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THICK_SIDE, bottom=THICK_SIDE)
TITLE_BORDER = Border(bottom=THICK_SIDE)

BODY_FONT = Font(name=FONT_NAME, size=BODY_SIZE)
HEADER_FONT = Font(name=FONT_NAME, size=BODY_SIZE, bold=True)
TITLE_FONT = Font(name=FONT_NAME, size=TITLE_SIZE, bold=True)
FOOTER_FONT = Font(name=FONT_NAME, size=8)
CRUCE_TITLE_FONT = Font(name=FONT_NAME, size=12, bold=True)
HEADER_FILL = PatternFill("solid", fgColor="D9E2F3")
OK_FILL = PatternFill("solid", fgColor="E7F4EC")
BAD_FILL = PatternFill("solid", fgColor="FDE8E6")
CRUCE_THIN = Border(
    left=Side(style="thin", color="B0B0B0"),
    right=Side(style="thin", color="B0B0B0"),
    top=Side(style="thin", color="B0B0B0"),
    bottom=Side(style="thin", color="B0B0B0"),
)


def build_attendance_workbook(report: AttendanceReport, reconcile: list[EmployeeReconcile] | None = None) -> bytes:
    workbook = Workbook()
    generated_at = datetime.now()

    eventos = workbook.active
    eventos.title = "Eventos"
    _write_eventos_sheet(eventos, report, generated_at)

    sesiones = workbook.create_sheet("Sesiones")
    _write_sesiones_sheet(sesiones, report, generated_at)

    resumen = workbook.create_sheet("Resumen recargos")
    _write_resumen_sheet(resumen, report, generated_at)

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


def _write_eventos_sheet(sheet: Worksheet, report: AttendanceReport, generated_at: datetime) -> None:
    headers = ["ID", "Nombre", "Fecha / Hora", "Estado", "Tipo de Registro"]
    col_count = len(headers)
    header_row = _write_report_title(sheet, "Reporte de Eventos", col_count)

    for col, header in enumerate(headers, start=1):
        cell = sheet.cell(header_row, col, header)
        cell.font = HEADER_FONT
        cell.border = HEADER_BORDER
        cell.alignment = Alignment(horizontal="left", vertical="center")

    events = report.events or _fallback_events(report.employees)
    row = header_row + 1
    for event in events:
        values = [
            _id_value(event.employee_id),
            event.name,
            event.stamped.strftime("%d/%m/%Y %H:%M"),
            event.estado or "",
            event.tipo or "Normal",
        ]
        for col, value in enumerate(values, start=1):
            cell = sheet.cell(row, col, value)
            cell.font = BODY_FONT
            cell.border = THIN
            cell.alignment = Alignment(horizontal="left", vertical="center")
        row += 1

    data_rows = max(0, row - header_row - 1)
    _write_sheet_footer(sheet, generated_at, data_rows, col_count, start_row=row + 1)
    _apply_page_setup(sheet, generated_at, title_rows=f"1:{header_row}")
    for index, width in enumerate([19.1, 33.5, 22.2, 22.9, 23.3], start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.row_dimensions[1].height = 28


def _write_sesiones_sheet(sheet: Worksheet, report: AttendanceReport, generated_at: datetime) -> None:
    headers = [
        "ID",
        "Nombre",
        "Inicio",
        "Fin",
        "Horas total",
        "Horas 50%",
        "Horas 25%",
        "Horas 100%",
        "Turno noche",
    ]
    col_count = len(headers)
    header_row = _write_report_title(sheet, "Reporte de Sesiones", col_count)

    for col, header in enumerate(headers, start=1):
        cell = sheet.cell(header_row, col, header)
        cell.font = HEADER_FONT
        cell.border = HEADER_BORDER
        cell.alignment = Alignment(horizontal="left", vertical="center")

    row = header_row + 1
    for employee in report.employees:
        for day in employee.days:
            if not day.clock_in or not day.clock_out:
                continue
            overnight = bool(day.clock_out.date() > day.clock_in.date()) or day.extra_25 > 0
            values = [
                _id_value(employee.employee_id),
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
                cell.border = THIN
                cell.alignment = Alignment(horizontal="left", vertical="center")
            row += 1

    data_rows = max(0, row - header_row - 1)
    _write_sheet_footer(sheet, generated_at, data_rows, col_count, start_row=row + 1)
    _apply_page_setup(sheet, generated_at, title_rows=f"1:{header_row}")
    for index, width in enumerate([10, 28, 18, 18, 12, 12, 12, 12, 12], start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.row_dimensions[1].height = 28


def _write_resumen_sheet(sheet: Worksheet, report: AttendanceReport, generated_at: datetime) -> None:
    headers = [
        "ID",
        "Nombre",
        "Sesiones",
        "Horas total",
        "Horas 50%",
        "Horas 25%",
        "Horas 100%",
    ]
    col_count = len(headers)
    header_row = _write_report_title(sheet, "Resumen recargos", col_count)

    for col, header in enumerate(headers, start=1):
        cell = sheet.cell(header_row, col, header)
        cell.font = HEADER_FONT
        cell.border = HEADER_BORDER
        cell.alignment = Alignment(horizontal="left", vertical="center")

    employees = sorted(report.employees, key=lambda emp: emp.name.lower())
    row = header_row + 1
    for employee in employees:
        sessions = sum(1 for day in employee.days if day.clock_in and day.clock_out)
        values = [
            _id_value(employee.employee_id),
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
            cell.border = THIN
            cell.alignment = Alignment(horizontal="left", vertical="center")
        row += 1

    data_rows = max(0, row - header_row - 1)
    _write_sheet_footer(sheet, generated_at, data_rows, col_count, start_row=row + 1)
    _apply_page_setup(sheet, generated_at, title_rows=f"1:{header_row}")
    for index, width in enumerate([10, 28, 12, 12, 12, 12, 12], start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.row_dimensions[1].height = 28


def _write_report_title(sheet: Worksheet, title: str, col_count: int) -> int:
    """Título centrado + línea gruesa (como el PDF). Devuelve la fila de encabezados."""
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=col_count)
    title_cell = sheet.cell(1, 1, title)
    title_cell.font = TITLE_FONT
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    for col in range(1, col_count + 1):
        sheet.cell(1, col).border = TITLE_BORDER
    return 2


def _write_sheet_footer(
    sheet: Worksheet,
    generated_at: datetime,
    data_rows: int,
    col_count: int,
    *,
    start_row: int,
) -> None:
    pages = max(1, math.ceil(data_rows / ROWS_PER_PAGE)) if data_rows else 1
    stamp = generated_at.strftime("%d/%m/%Y %H:%M")
    left = sheet.cell(start_row, 1, f"Fecha / Hora:{stamp}")
    left.font = FOOTER_FONT
    left.alignment = Alignment(horizontal="left")
    right = sheet.cell(start_row, col_count, f"Página: 1 / {pages}")
    right.font = Font(name=FONT_NAME, size=8, bold=True)
    right.alignment = Alignment(horizontal="right")


def _apply_page_setup(sheet: Worksheet, generated_at: datetime, *, title_rows: str) -> None:
    stamp = generated_at.strftime("%d/%m/%Y %H:%M")
    sheet.oddFooter.left.text = f"Fecha / Hora:{stamp}"
    sheet.oddFooter.right.text = "Página: &P / &N"
    sheet.evenFooter.left.text = f"Fecha / Hora:{stamp}"
    sheet.evenFooter.right.text = "Página: &P / &N"
    sheet.print_title_rows = title_rows
    sheet.page_margins = PageMargins(left=0.5, right=0.5, top=0.6, bottom=0.7, header=0.2, footer=0.3)
    sheet.page_setup.orientation = "portrait"
    sheet.page_setup.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_view.showGridLines = False


def _id_value(value) -> int | str:
    if value in (None, ""):
        return ""
    text = str(value).strip()
    if text.isdigit():
        return int(text)
    return text


def _write_reconcile_sheet(
    sheet: Worksheet,
    report: AttendanceReport,
    reconcile: list[EmployeeReconcile],
) -> None:
    sheet["A1"] = "Cruce de horas extra: roles de pago vs asistencia"
    sheet["A1"].font = CRUCE_TITLE_FONT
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
        cell.font = Font(name=FONT_NAME, bold=True, size=10)
        cell.border = CRUCE_THIN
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
                cell.border = CRUCE_THIN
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
