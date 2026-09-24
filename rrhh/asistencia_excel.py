from __future__ import annotations

import io
import re
import unicodedata
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from rrhh.asistencia import AttendanceEmployee, AttendanceReport, EmployeeReconcile
from rrhh.export_zip import unique_name
from rrhh.nombres import names_match

NUMBER_FORMAT = "0.00"
THIN = Border(
    left=Side(style="thin", color="C5D5C5"),
    right=Side(style="thin", color="C5D5C5"),
    top=Side(style="thin", color="C5D5C5"),
    bottom=Side(style="thin", color="C5D5C5"),
)
HEADER_FILL = PatternFill("solid", fgColor="1B4D3E")
HEADER_FONT = Font(name="Arial", bold=True, color="FFFFFF", size=10)
TITLE_FONT = Font(name="Arial", bold=True, size=14, color="1B4D3E")
SUB_FONT = Font(name="Arial", bold=True, size=11, color="1B4D3E")
BODY_FONT = Font(name="Arial", size=10)
BOLD_FONT = Font(name="Arial", size=10, bold=True)
OK_FILL = PatternFill("solid", fgColor="E7F4EC")
WARN_FILL = PatternFill("solid", fgColor="FFF4D6")
BAD_FILL = PatternFill("solid", fgColor="FDE8E6")
NIGHT_FILL = PatternFill("solid", fgColor="E8EEF7")
WEEKEND_FILL = PatternFill("solid", fgColor="FFF4D6")


def build_attendance_workbook(report: AttendanceReport, reconcile: list[EmployeeReconcile] | None = None) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Asistencia"
    _write_attendance_sheet(sheet, report)

    summary = workbook.create_sheet("Horas extra")
    _write_summary_sheet(summary, report)

    cruce = workbook.create_sheet("Cruce con roles")
    _write_reconcile_sheet(cruce, report, reconcile or [])

    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_one_employee_workbook(
    report: AttendanceReport,
    employee: AttendanceEmployee,
    reconcile: list[EmployeeReconcile] | None = None,
) -> bytes:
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


def _write_attendance_sheet(sheet: Worksheet, report: AttendanceReport) -> None:
    headers = [
        "Fecha",
        "Día",
        "Entrada",
        "Salida",
        "Horas",
        "Regular",
        "Extra 50%",
        "Extra 25%",
        "Extra 100%",
        "Observación",
    ]
    sheet["A1"] = report.company or "TERMOEK TERMOENCOGIBLES Y EMPAQUES S.A."
    sheet["A1"].font = TITLE_FONT
    sheet.merge_cells("A1:J1")
    sheet["A2"] = (
        f"{report.title or 'REPORTE DE ASISTENCIA'}"
        + (" — MODIFICADO" if report.modified else "")
    )
    sheet["A2"].font = SUB_FONT
    sheet.merge_cells("A2:J2")
    sheet["A3"] = f"Periodo: {report.period_label}"
    sheet["A3"].font = BODY_FONT
    sheet["F3"] = (
        "Extras iguales al rol ajustado (25%, 50% o 100%). "
        "50% después de las 17:00 · 25% noche · 100% fin de semana o feriado"
        if report.modified
        else "50% = después de las 17:00  ·  25% = se queda de noche  ·  100% = fin de semana o feriado"
    )
    sheet["F3"].font = Font(name="Arial", size=9, italic=True, color="5C6F64")
    sheet.merge_cells("F3:J3")

    row = 5
    for employee in report.employees:
        sheet.cell(row, 1, f"Empleado: {employee.name}").font = SUB_FONT
        sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=5)
        meta = []
        if employee.employee_id:
            meta.append(f"Cédula: {employee.employee_id}")
        if employee.department:
            meta.append(f"Departamento: {employee.department}")
        if meta:
            sheet.cell(row, 6, "   ".join(meta)).font = BODY_FONT
        row += 1

        for col, header in enumerate(headers, start=1):
            cell = sheet.cell(row, col, header)
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(horizontal="center")
            cell.border = THIN
        row += 1

        if not employee.days:
            sheet.cell(row, 1, "Sin marcas de asistencia").font = BODY_FONT
            row += 2
            continue

        for day in employee.days:
            values = [
                day.day.strftime("%d/%m/%Y"),
                day.weekday,
                day.clock_in.strftime("%H:%M") if day.clock_in else "",
                _format_out(day),
                day.worked_hours,
                day.regular_hours,
                day.extra_50,
                day.extra_25,
                day.extra_100,
                day.note,
            ]
            fill = None
            if day.extra_100:
                fill = WEEKEND_FILL
            elif day.extra_25:
                fill = NIGHT_FILL
            for col, value in enumerate(values, start=1):
                cell = sheet.cell(row, col, value)
                cell.font = BODY_FONT
                cell.border = THIN
                if fill:
                    cell.fill = fill
                if col >= 5 and col <= 9:
                    cell.number_format = NUMBER_FORMAT
                    cell.alignment = Alignment(horizontal="right")
            row += 1

        totals = [
            "TOTAL",
            "",
            "",
            "",
            employee.regular_hours + employee.extra_50 + employee.extra_25 + employee.extra_100,
            employee.regular_hours,
            employee.extra_50,
            employee.extra_25,
            employee.extra_100,
            "",
        ]
        for col, value in enumerate(totals, start=1):
            cell = sheet.cell(row, col, value)
            cell.font = BOLD_FONT
            cell.border = THIN
            if col >= 5 and col <= 9:
                cell.number_format = NUMBER_FORMAT
        row += 2

    widths = [14, 12, 10, 12, 10, 10, 12, 12, 12, 42]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A5"
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.oddHeader.left.text = report.company
    sheet.oddFooter.center.text = "Página &P de &N"


def _write_summary_sheet(sheet: Worksheet, report: AttendanceReport) -> None:
    sheet["A1"] = "Horas extra iguales al rol (25% / 50% / 100%)"
    sheet["A1"].font = TITLE_FONT
    sheet["A2"] = (
        "Las columnas 50%, 25% y 100% son las mismas horas del rol. "
        "Si el rol tiene 60 h extra, aquí se ven 60 h. Reloj = marcas del PDF."
    )
    sheet["A2"].font = BODY_FONT
    headers = [
        "Empleado",
        "50% reloj",
        "50% rol",
        "25% reloj",
        "25% rol",
        "100% reloj",
        "100% rol",
        "Total extra rol",
        "Días con extra",
    ]
    for col, header in enumerate(headers, start=1):
        cell = sheet.cell(4, col, header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.border = THIN

    row = 5
    for employee in report.employees:
        extra_total = employee.extra_50 + employee.extra_25 + employee.extra_100
        days_with_extra = sum(1 for day in employee.days if day.extra_50 or day.extra_25 or day.extra_100)
        values = [
            employee.name,
            employee.clock_extra_50 if employee.clock_extra_50 is not None else employee.extra_50,
            employee.extra_50,
            employee.clock_extra_25 if employee.clock_extra_25 is not None else employee.extra_25,
            employee.extra_25,
            employee.clock_extra_100 if employee.clock_extra_100 is not None else employee.extra_100,
            employee.extra_100,
            extra_total,
            days_with_extra,
        ]
        for col, value in enumerate(values, start=1):
            cell = sheet.cell(row, col, value)
            cell.font = BODY_FONT
            cell.border = THIN
            if col > 1:
                cell.number_format = NUMBER_FORMAT if col < 9 else "0"
        if extra_total:
            for col in range(1, 10):
                sheet.cell(row, col).fill = WARN_FILL
        row += 1

    if row == 5:
        sheet.cell(row, 1, "No hay operarios en este PDF.").font = BODY_FONT

    for index, width in enumerate([42, 12, 12, 12, 12, 12, 12, 14, 16], start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width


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
        cell.font = HEADER_FONT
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
                "Sí" if row.coincides else "No",
                *_rate_triplet(rate_map.get(50)),
                *_rate_triplet(rate_map.get(25)),
                *_rate_triplet(rate_map.get(100)),
                row.note,
            ]
            fill = OK_FILL if row.coincides else BAD_FILL
            for col, value in enumerate(values, start=1):
                cell = sheet.cell(excel_row, col, value)
                cell.font = BODY_FONT
                cell.border = THIN
                cell.fill = fill
                if col >= 4 and col <= 12 and isinstance(value, (int, float)):
                    cell.number_format = NUMBER_FORMAT

    sheet.row_dimensions[4].height = 30
    widths = [34, 28, 12, 11, 14, 11, 11, 14, 11, 11, 14, 11, 64]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width


def _rate_triplet(rate) -> tuple[float, float, float]:
    if not rate:
        return 0.0, 0.0, 0.0
    return rate.payroll_hours, rate.attendance_hours, rate.delta_hours


def _format_out(day) -> str:
    if not day.clock_out:
        return ""
    stamp = day.clock_out.strftime("%H:%M")
    if day.clock_in and day.clock_out.date() > day.clock_in.date():
        return f"{stamp} (+1)"
    return stamp
