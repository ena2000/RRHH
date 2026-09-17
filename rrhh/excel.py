from __future__ import annotations

import io
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.worksheet import Worksheet

try:
    import xlrd
except ImportError:  # pragma: no cover
    xlrd = None

from rrhh.filename import adjusted_file_name, parse_employee_from_filename
from rrhh.models import AdjustedRol, AdjustmentMeta, IncomeLine, ProcessedRol
from rrhh.parse import extract_employee_name, parse_income_grid
from rrhh.redistribute import redistribute_overtime
from rrhh.xls_format import (
    apply_xlrd_style,
    copy_cell_style,
    copy_row_style,
    copy_xlrd_sheet_layout,
    default_font_from_xlrd,
    set_workbook_default_font,
)

NUMBER_FORMAT = "#,##0.00"


def process_rol_files(files: list[tuple[str, bytes]], cap: float) -> list[ProcessedRol]:
    processed: list[ProcessedRol] = []
    for file_name, data in files:
        try:
            parsed = parse_rol_workbook(file_name, data)
            parsed.adjusted = redistribute_overtime(parsed.lines, cap)
            processed.append(parsed)
        except Exception as exc:  # noqa: BLE001
            processed.append(
                ProcessedRol(
                    file_name=file_name,
                    employee_name=parse_employee_from_filename(file_name),
                    sheet_name="",
                    original_bytes=data,
                    output_file_name=adjusted_file_name(file_name),
                    adjusted=AdjustedRol(
                        original_lines=[],
                        adjusted_lines=[],
                        meta=AdjustmentMeta(
                            changed=False,
                            original_hours=0,
                            adjusted_hours=0,
                            original_overtime_amount=0,
                            adjusted_overtime_amount=0,
                            bonus_amount=0,
                            cap=cap,
                            note=str(exc),
                        ),
                    ),
                    error=f"No pude leer {file_name}: {exc}",
                    lines=[],
                )
            )
    return processed


def parse_rol_workbook(file_name: str, data: bytes) -> ProcessedRol:
    workbook = load_any_workbook(file_name, data)
    sheet = pick_sheet(workbook)
    grid = sheet_to_grid(sheet)
    fallback = parse_employee_from_filename(file_name)
    lines = parse_income_grid(grid)
    for line in lines:
        line.sheet_name = sheet.title
    return ProcessedRol(
        file_name=file_name,
        employee_name=extract_employee_name(grid, fallback),
        sheet_name=sheet.title,
        original_bytes=data,
        output_file_name=adjusted_file_name(file_name),
        adjusted=AdjustedRol(original_lines=lines, adjusted_lines=lines, meta=AdjustmentMeta(
            changed=False,
            original_hours=0,
            adjusted_hours=0,
            original_overtime_amount=0,
            adjusted_overtime_amount=0,
            bonus_amount=0,
            cap=48,
            note="",
        )),
        lines=lines,
    )


def build_adjusted_workbook(rol: ProcessedRol) -> bytes:
    workbook = load_any_workbook(rol.file_name, rol.original_bytes)
    sheet = workbook[rol.sheet_name] if rol.sheet_name in workbook.sheetnames else pick_sheet(workbook)
    apply_adjusted_lines(sheet, rol.adjusted.original_lines, rol.adjusted.adjusted_lines)
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def load_any_workbook(file_name: str, data: bytes) -> Workbook:
    if data.startswith(b"PK") or file_name.lower().endswith((".xlsx", ".xlsm")):
        return _load_xlsx(data, file_name)
    return workbook_from_xls(data)


def _load_xlsx(data: bytes, file_name: str) -> Workbook:
    keep_vba = file_name.lower().endswith(".xlsm")
    kwargs = {"data_only": False, "keep_vba": keep_vba, "keep_links": True}
    try:
        return load_workbook(io.BytesIO(data), rich_text=True, **kwargs)
    except TypeError:
        return load_workbook(io.BytesIO(data), **kwargs)


def workbook_from_xls(data: bytes) -> Workbook:
    if xlrd is None:
        raise RuntimeError("Falta xlrd para leer archivos .xls")
    try:
        book = xlrd.open_workbook(file_contents=data, formatting_info=True)
        with_style = True
    except Exception:
        book = xlrd.open_workbook(file_contents=data)
        with_style = False
    workbook = Workbook()
    workbook.remove(workbook.active)
    for source in book.sheets():
        sheet = workbook.create_sheet(title=(source.name or "Rol")[:31])
        _fill_sheet_from_xls(book, source, sheet, with_style)
        if with_style:
            copy_xlrd_sheet_layout(book, source, sheet)
    if not workbook.sheetnames:
        workbook.create_sheet("Rol")
    if with_style:
        name, size = default_font_from_xlrd(book)
        set_workbook_default_font(workbook, name, size)
    return workbook


def _fill_sheet_from_xls(book, source, sheet, with_style: bool) -> None:
    ncols = source.ncols
    for r in range(source.nrows):
        row_len = source.row_len(r) if hasattr(source, "row_len") else ncols
        for c in range(max(row_len, ncols)):
            cell = source.cell(r, c)
            value = _xlrd_value(book, cell)
            target = sheet.cell(r + 1, c + 1, value)
            if with_style:
                apply_xlrd_style(book, cell, target)


def _xlrd_value(book, cell):
    value = cell.value
    if cell.ctype == xlrd.XL_CELL_DATE:
        return xlrd.xldate_as_datetime(cell.value, book.datemode)
    if cell.ctype == xlrd.XL_CELL_NUMBER:
        return float(cell.value)
    if cell.ctype == xlrd.XL_CELL_BOOLEAN:
        return bool(cell.value)
    if cell.ctype == xlrd.XL_CELL_EMPTY:
        return None
    return str(value) if value is not None else None


def sheet_to_grid(sheet: Worksheet) -> list[list[object]]:
    max_row = sheet.max_row or 1
    max_col = sheet.max_column or 1
    grid: list[list[object]] = []
    for r in range(1, max_row + 1):
        row = []
        for c in range(1, max_col + 1):
            row.append(sheet.cell(r, c).value)
        grid.append(row)
    return grid


def pick_sheet(workbook: Workbook) -> Worksheet:
    for sheet in workbook.worksheets:
        blob = " ".join(
            str(cell.value).lower()
            for row in sheet.iter_rows(max_row=40, max_col=12)
            for cell in row
            if cell.value is not None
        )
        if "ingresos" in blob or "horas extra" in blob:
            return sheet
    return workbook.worksheets[0]


def pick_xlrd_sheet(book: xlrd.Book):
    for sheet in book.sheets():
        blob = " ".join(
            str(sheet.cell_value(r, c)).lower()
            for r in range(min(sheet.nrows, 40))
            for c in range(min(sheet.ncols, 12))
        )
        if "ingresos" in blob or "horas extra" in blob:
            return sheet
    return book.sheet_by_index(0)


def apply_adjusted_lines(
    sheet: Worksheet,
    original_lines: list[IncomeLine],
    adjusted_lines: list[IncomeLine],
) -> None:
    original_overtime = [line for line in original_lines if line.kind == "horas_extra_detalle"]
    adjusted_overtime = [line for line in adjusted_lines if line.kind == "horas_extra_detalle"]
    kept_keys = {_cell_key(line) for line in adjusted_overtime}

    for line in original_overtime:
        if not line.concept_cell or not line.amount_cell:
            continue
        if _cell_key(line) not in kept_keys:
            _write_cell(sheet, line.concept_cell.r, line.concept_cell.c, "")
            _write_cell(sheet, line.amount_cell.r, line.amount_cell.c, "")

    for line in adjusted_overtime:
        if not line.concept_cell or not line.amount_cell:
            continue
        _write_cell(sheet, line.concept_cell.r, line.concept_cell.c, line.concept)
        _write_number(sheet, line.amount_cell.r, line.amount_cell.c, line.amount)

    original_bonus = next((line for line in original_lines if line.kind == "bonificaciones"), None)
    adjusted_bonus = next((line for line in adjusted_lines if line.kind == "bonificaciones"), None)

    if adjusted_bonus and original_bonus and original_bonus.concept_cell and original_bonus.amount_cell:
        _write_number(sheet, original_bonus.amount_cell.r, original_bonus.amount_cell.c, adjusted_bonus.amount)
        return

    if not adjusted_bonus or original_bonus:
        return

    last_overtime = original_overtime[-1] if original_overtime else None
    insert_at = (last_overtime.concept_cell.r if last_overtime and last_overtime.concept_cell else _last_income_row(original_lines)) + 1
    style_from = last_overtime.concept_cell.r if last_overtime and last_overtime.concept_cell else insert_at - 1
    sheet.insert_rows(insert_at + 1)
    concept_col = last_overtime.concept_cell.c if last_overtime and last_overtime.concept_cell else 0
    amount_col = last_overtime.amount_cell.c if last_overtime and last_overtime.amount_cell else concept_col + 1
    if style_from >= 0:
        copy_row_style(sheet, style_from, insert_at, min_cols=max(amount_col + 1, 8))

    _write_cell(sheet, insert_at, concept_col, "BONIFICACIONES")
    _write_number(sheet, insert_at, amount_col, adjusted_bonus.amount)
    if last_overtime and last_overtime.concept_cell:
        copy_cell_style(
            sheet.cell(last_overtime.concept_cell.r + 1, last_overtime.concept_cell.c + 1),
            sheet.cell(insert_at + 1, concept_col + 1),
        )
    if last_overtime and last_overtime.amount_cell:
        source_amount = sheet.cell(last_overtime.amount_cell.r + 1, last_overtime.amount_cell.c + 1)
        target_amount = sheet.cell(insert_at + 1, amount_col + 1)
        copy_cell_style(source_amount, target_amount)


def _last_income_row(lines: list[IncomeLine]) -> int:
    with_cells = [line for line in lines if line.kind != "total" and line.concept_cell]
    if not with_cells:
        return 0
    return with_cells[-1].concept_cell.r  # type: ignore[union-attr]


def _cell_key(line: IncomeLine) -> str:
    cell = line.concept_cell
    return f"{cell.r if cell else 'x'}:{cell.c if cell else 'x'}:{line.percent or ''}"


def _write_cell(sheet: Worksheet, row: int, col: int, value: object) -> None:
    cell = sheet.cell(row + 1, col + 1)
    cell.value = value


def _write_number(sheet: Worksheet, row: int, col: int, value: float) -> None:
    cell = sheet.cell(row + 1, col + 1)
    original_format = cell.number_format
    cell.value = value
    if original_format:
        cell.number_format = original_format
    else:
        cell.number_format = NUMBER_FORMAT


def create_sample_rol(
    employee_name: str,
    month: str,
    ingresos: list[tuple[str, float]],
    egresos: list[tuple[str, float]] | None = None,
) -> bytes:
    egresos = egresos or [("IESS PERSONAL", 45.12), ("Total Egresos", 45.12)]
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Rol"

    body_font = Font(name="Arial", size=10)
    bold_font = Font(name="Arial", size=10, bold=True)
    title_font = Font(name="Arial", bold=True, size=14, color="1B4D3E")
    header_fill = PatternFill("solid", fgColor="1B4D3E")
    header_font = Font(name="Arial", bold=True, color="FFFFFF")
    thin = Border(
        left=Side(style="thin", color="C5D5C5"),
        right=Side(style="thin", color="C5D5C5"),
        top=Side(style="thin", color="C5D5C5"),
        bottom=Side(style="thin", color="C5D5C5"),
    )

    sheet["A1"] = "ROL DE PAGOS"
    sheet["A1"].font = title_font
    sheet["C1"] = f"MES {month}"
    sheet["A2"] = "Empleado:"
    sheet["B2"] = employee_name
    sheet["B4"] = "INGRESOS"
    sheet["D4"] = "EGRESOS"
    sheet["B4"].fill = header_fill
    sheet["B4"].font = header_font
    sheet["D4"].fill = header_fill
    sheet["D4"].font = header_font
    sheet["B4"].alignment = Alignment(horizontal="center")
    sheet["D4"].alignment = Alignment(horizontal="center")

    max_len = max(len(ingresos), len(egresos))
    for index in range(max_len):
        row = 5 + index
        if index < len(ingresos):
            concept, amount = ingresos[index]
            sheet.cell(row, 1, concept)
            amount_cell = sheet.cell(row, 2, amount)
            amount_cell.number_format = NUMBER_FORMAT
            amount_cell.border = thin
            sheet.cell(row, 1).border = thin
            if concept.startswith("Total"):
                sheet.cell(row, 1).font = bold_font
                amount_cell.font = bold_font
            else:
                sheet.cell(row, 1).font = body_font
                amount_cell.font = body_font
        if index < len(egresos):
            concept, amount = egresos[index]
            sheet.cell(row, 4, concept)
            amount_cell = sheet.cell(row, 5, amount)
            amount_cell.number_format = NUMBER_FORMAT
            amount_cell.border = thin
            sheet.cell(row, 4).border = thin
            sheet.cell(row, 4).font = body_font
            amount_cell.font = body_font

    sheet.column_dimensions["A"].width = 42
    sheet.column_dimensions["B"].width = 14
    sheet.column_dimensions["C"].width = 14
    sheet.column_dimensions["D"].width = 22
    sheet.column_dimensions["E"].width = 14

    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


BAQUE_INGRESOS = [
    ("SUELDO", 492.02),
    ("HORAS EXTRA", 37.44),
    ("FONDOS RESERVA", 75.74),
    ("HORAS EXTRA (33.50 hrs. al 50%)", 103.02),
    ("HORAS EXTRA (67.50 hrs. al 100%)", 276.76),
    ("Total Ingresos", 984.98),
]


def write_example_files(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    examples = [
        (
            "Rol_8_BAQUE RONQUILLO HECTOR LUIS.xlsx",
            "BAQUE RONQUILLO HECTOR LUIS",
            BAQUE_INGRESOS,
        ),
        (
            "Rol_8_CASTRO MENDEZ LUIS ALBERTO.xlsx",
            "CASTRO MENDEZ LUIS ALBERTO",
            [
                ("SUELDO", 460.00),
                ("HORAS EXTRA", 18.40),
                ("FONDOS RESERVA", 70.84),
                ("HORAS EXTRA (20.00 hrs. al 50%)", 61.50),
                ("HORAS EXTRA (55.00 hrs. al 100%)", 225.50),
                ("Total Ingresos", 836.24),
            ],
        ),
        (
            "Rol_8_PEREZ ANDRADE MARIA JOSE.xlsx",
            "PEREZ ANDRADE MARIA JOSE",
            [
                ("SUELDO", 520.00),
                ("FONDOS RESERVA", 80.08),
                ("HORAS EXTRA (12.00 hrs. al 50%)", 36.90),
                ("HORAS EXTRA (8.00 hrs. al 100%)", 32.80),
                ("Total Ingresos", 669.78),
            ],
        ),
    ]
    for file_name, employee, ingresos in examples:
        (directory / file_name).write_bytes(create_sample_rol(employee, "8", ingresos))
