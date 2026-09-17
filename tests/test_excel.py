from io import BytesIO
from zipfile import ZipFile

from openpyxl import load_workbook

from rrhh.excel import BAQUE_INGRESOS, build_adjusted_workbook, create_sample_rol, parse_rol_workbook, process_rol_files
from rrhh.export_zip import build_zip
from rrhh.redistribute import redistribute_overtime


def test_excel_roundtrip_inserts_bonus():
    data = create_sample_rol("BAQUE RONQUILLO HECTOR LUIS", "8", BAQUE_INGRESOS)
    parsed = parse_rol_workbook("Rol_8_BAQUE RONQUILLO HECTOR LUIS.xls", data)
    assert parsed.employee_name == "BAQUE RONQUILLO HECTOR LUIS"
    assert len([line for line in parsed.lines if line.kind == "horas_extra_detalle"]) == 2

    parsed.adjusted = redistribute_overtime(parsed.lines, 48)
    output = build_adjusted_workbook(parsed)
    workbook = load_workbook(BytesIO(output), data_only=True)
    sheet = workbook.active
    grid = [[cell.value for cell in row] for row in sheet.iter_rows()]
    concepts = [row[0] for row in grid if row and row[0]]
    assert "BONIFICACIONES" in concepts
    assert "HORAS EXTRA (14.50 hrs. al 100%)" in concepts
    assert "HORAS EXTRA (33.50 hrs. al 50%)" in concepts

    bonus_row = next(row for row in grid if row[0] == "BONIFICACIONES")
    overtime_row = next(row for row in grid if row[0] == "HORAS EXTRA (14.50 hrs. al 100%)")
    total_row = next(row for row in grid if row[0] == "Total Ingresos")
    assert float(bonus_row[1]) == 217.31
    assert float(overtime_row[1]) == 59.45
    assert float(total_row[1]) == 984.98
    assert grid.index(bonus_row) == grid.index(overtime_row) + 1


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
