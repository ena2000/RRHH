from io import BytesIO
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook

from rrhh.excel import BAQUE_INGRESOS, build_adjusted_workbook, create_sample_rol, parse_rol_workbook, process_rol_files
from rrhh.export_zip import build_zip
from rrhh.redistribute import redistribute_overtime


def test_excel_roundtrip_inserts_bonus():
    data = create_sample_rol("BAQUE RONQUILLO HECTOR LUIS", "8", BAQUE_INGRESOS)
    parsed = parse_rol_workbook("Rol_8_BAQUE RONQUILLO HECTOR LUIS.xls", data)
    assert parsed.employee_name == "BAQUE RONQUILLO HECTOR LUIS"
    assert len([line for line in parsed.lines if line.kind == "horas_extra_detalle"]) == 2

    parsed.adjusted = redistribute_overtime(parsed.lines, 48, parsed.employee_name)
    output = build_adjusted_workbook(parsed)
    workbook = load_workbook(BytesIO(output), data_only=True)
    sheet = workbook.active
    grid = [[cell.value for cell in row] for row in sheet.iter_rows()]
    concepts = [row[0] for row in grid if row and row[0]]
    assert "BONIFICACIONES" in concepts
    overtime_concepts = [c for c in concepts if isinstance(c, str) and "HORAS EXTRA (" in c]
    assert any("hrs. al 50%)" in c for c in overtime_concepts)
    assert not any("hrs. al 100%)" in c for c in overtime_concepts)
    assert all("33.50" not in c and "67.50" not in c for c in overtime_concepts)

    bonus_row = next(row for row in grid if row[0] == "BONIFICACIONES")
    overtime_row = next(row for row in grid if isinstance(row[0], str) and "al 50%)" in row[0])
    total_row = next(row for row in grid if row[0] == "Total Ingresos")
    assert float(bonus_row[1]) == 350
    assert float(total_row[1]) == 984.98
    assert grid.index(overtime_row) < grid.index(bonus_row) < grid.index(total_row)


def test_zip_contains_every_adjusted_excel():
    files = [
        (
            "Rol_8_BAQUE RONQUILLO HECTOR LUIS.xlsx",
            create_sample_rol("BAQUE RONQUILLO HECTOR LUIS", "8", BAQUE_INGRESOS),
        ),
        (
            "Rol_8_PEREZ ANDRADE MARIA JOSE.xlsx",
            create_sample_rol(
                "PEREZ ANDRADE MARIA JOSE",
                "8",
                [
                    ("SUELDO", 520.0),
                    ("FONDOS RESERVA", 80.08),
                    ("HORAS EXTRA (12.00 hrs. al 50%)", 36.9),
                    ("HORAS EXTRA (8.00 hrs. al 100%)", 32.8),
                    ("Total Ingresos", 669.78),
                ],
            ),
        ),
    ]
    roles = process_rol_files(files, 48)
    payload = build_zip(roles)
    with ZipFile(BytesIO(payload)) as archive:
        names = archive.namelist()
    assert len(names) == 2
    assert any("BAQUE" in name for name in names)
    assert any("PEREZ" in name for name in names)


def test_keeps_times_new_roman_bold_and_fill():
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Rol"
    body = Font(name="Times New Roman", size=12, bold=False)
    bold = Font(name="Times New Roman", size=12, bold=True)
    fill = PatternFill("solid", fgColor="FFF2CC")
    sheet["A1"] = "INGRESOS"
    sheet["A1"].font = bold
    sheet["A2"] = "SUELDO"
    sheet["B2"] = 400
    sheet["A2"].font = body
    sheet["B2"].font = body
    sheet["B2"].number_format = '"$"#,##0.00'
    sheet["A3"] = "HORAS EXTRA (60.00 hrs. al 100%)"
    sheet["B3"] = 240
    sheet["A3"].font = body
    sheet["B3"].font = body
    sheet["B3"].number_format = '"$"#,##0.00'
    sheet["B3"].fill = fill
    sheet["A4"] = "Total Ingresos"
    sheet["B4"] = 640
    sheet["A4"].font = bold
    sheet["B4"].font = bold
    sheet.column_dimensions["A"].width = 38
    buffer = BytesIO()
    workbook.save(buffer)

    parsed = parse_rol_workbook("rol.xlsx", buffer.getvalue())
    parsed.adjusted = redistribute_overtime(parsed.lines, 48, "HECTOR BAQUE")
    output = build_adjusted_workbook(parsed)
    result = load_workbook(BytesIO(output)).active

    overtime = next(
        (
            cell
            for row in result.iter_rows()
            for cell in row
            if isinstance(cell.value, str) and cell.value.startswith("HORAS EXTRA")
        ),
        None,
    )
    bonus = next(cell for row in result.iter_rows() for cell in row if cell.value == "BONIFICACIONES")
    total = next(cell for row in result.iter_rows() for cell in row if cell.value == "Total Ingresos")
    bonus_amount = result.cell(bonus.row, 2)

    # Con bono $350 el cupo flexible puede quedar en 0 → se borran líneas en $0.
    if overtime is not None:
        assert overtime.font.name == "Times New Roman"
        assert overtime.font.size == 12
    assert bonus.font.name == "Times New Roman"
    assert bonus.font.size == 12
    assert bonus.font.bold is not True
    assert total.font.name == "Times New Roman"
    assert total.font.bold is True
    assert bonus_amount.number_format == '"$"#,##0.00'
    assert result.column_dimensions["A"].width == 38


def test_keeps_original_font_and_bold():
    data = create_sample_rol("BAQUE RONQUILLO HECTOR LUIS", "8", BAQUE_INGRESOS)
    original = load_workbook(BytesIO(data))
    overtime_font = original.active["A8"].font
    total_font = original.active["A10"].font
    assert overtime_font.name == "Arial"
    assert overtime_font.bold is not True
    assert total_font.bold is True

    parsed = parse_rol_workbook("Rol_8_BAQUE.xlsx", data)
    parsed.adjusted = redistribute_overtime(parsed.lines, 48, "BAQUE RONQUILLO HECTOR LUIS")
    output = build_adjusted_workbook(parsed)
    workbook = load_workbook(BytesIO(output))
    sheet = workbook.active

    overtime_50 = next(
        cell
        for row in sheet.iter_rows()
        for cell in row
        if isinstance(cell.value, str) and "al 50%)" in cell.value and "HORAS EXTRA" in cell.value
    )
    assert not any(
        isinstance(cell.value, str) and "al 100%)" in cell.value and "HORAS EXTRA" in cell.value
        for row in sheet.iter_rows()
        for cell in row
    )
    bonus = next(cell for row in sheet.iter_rows() for cell in row if cell.value == "BONIFICACIONES")
    total = next(cell for row in sheet.iter_rows() for cell in row if cell.value == "Total Ingresos")

    assert "33.50" not in str(overtime_50.value)
    assert overtime_50.font.name == "Arial"
    assert bonus.font.name == "Arial"
    assert total.font.name == "Arial"
    assert total.font.bold is True


def test_xls_keeps_arial_bold():
    xlwt = pytest.importorskip("xlwt")
    import xlwt as xlwt_mod

    book = xlwt_mod.Workbook()
    sheet = book.add_sheet("Rol")
    header = xlwt_mod.easyxf("font: name Arial, bold on, height 280")
    body = xlwt_mod.easyxf("font: name Arial, height 200", num_format_str="0.00")
    sheet.write(0, 0, "INGRESOS", header)
    sheet.write(1, 0, "SUELDO", body)
    sheet.write(1, 1, 400, body)
    sheet.write(2, 0, "HORAS EXTRA (60.00 hrs. al 100%)", body)
    sheet.write(2, 1, 240, body)
    sheet.write(3, 0, "Total Ingresos", header)
    sheet.write(3, 1, 640, header)
    buffer = BytesIO()
    book.save(buffer)
    data = buffer.getvalue()

    parsed = parse_rol_workbook("rol.xls", data)
    parsed.adjusted = redistribute_overtime(parsed.lines, 48, "GUIDO BAQUE")
    output = build_adjusted_workbook(parsed)
    workbook = load_workbook(BytesIO(output))
    ws = workbook.active
    overtime = next(cell for row in ws.iter_rows() for cell in row if isinstance(cell.value, str) and cell.value.startswith("HORAS EXTRA"))
    bonus = next(cell for row in ws.iter_rows() for cell in row if cell.value == "BONIFICACIONES")
    total = next(cell for row in ws.iter_rows() for cell in row if cell.value == "Total Ingresos")
    assert overtime.font.name == "Arial"
    assert bonus.font.name == "Arial"
    assert total.font.bold is True
    assert total.font.name == "Arial"
