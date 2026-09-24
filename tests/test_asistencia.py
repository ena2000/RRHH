from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from rrhh.asistencia import classify_shift, reconcile_with_roles
from rrhh.asistencia_ajuste import apply_roles_to_attendance
from rrhh.asistencia_excel import attendance_export_name, build_attendance_workbook
from rrhh.asistencia_pdf import parse_attendance_pdf
from rrhh.asistencia_sample import SAMPLE_TARGETS, build_sample_pdf, build_sample_report
from rrhh.excel import BAQUE_INGRESOS, create_sample_rol, process_rol_files
from rrhh.feriados import easter_date, ecuador_holidays
from rrhh.nombres import names_match
from rrhh.web import app

client = TestClient(app)
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

MALATS_INGRESOS = [
    ("SUELDO", 495.00),
    ("FONDOS RESERVA", 68.42),
    ("HORAS EXTRA (30.38 hrs. al 50%)", 93.99),
    ("HORAS EXTRA (17.62 hrs. al 100%)", 72.68),
    ("BONIFICACIONES", 159.72),
    ("Total Ingresos", 889.81),
]


def test_easter_2026_and_august_holiday():
    assert easter_date(2026) == date(2026, 4, 5)
    holidays = ecuador_holidays(2026)
    assert date(2026, 8, 10) in holidays
    assert date(2026, 2, 16) in holidays
    assert date(2026, 2, 17) in holidays
    assert date(2026, 4, 3) in holidays


def test_weekday_after_five_is_50():
    hours = classify_shift(
        datetime(2026, 8, 3, 7, 0),
        datetime(2026, 8, 3, 19, 0),
        set(),
    )
    assert hours["regular"] == 10
    assert hours[50] == 2
    assert hours[25] == 0
    assert hours[100] == 0


def test_overnight_stay_is_25():
    hours = classify_shift(
        datetime(2026, 8, 3, 7, 0),
        datetime(2026, 8, 4, 2, 0),
        set(),
    )
    assert hours[50] == 2
    assert hours[25] == 7
    assert hours[100] == 0


def test_friday_evening_splits_50_and_25():
    hours = classify_shift(
        datetime(2026, 8, 7, 17, 0),
        datetime(2026, 8, 7, 22, 0),
        set(),
    )
    assert hours[50] == 2
    assert hours[25] == 3


def test_weekend_and_holiday_are_100():
    saturday = classify_shift(
        datetime(2026, 8, 1, 7, 0),
        datetime(2026, 8, 1, 15, 0),
        set(),
    )
    holiday = classify_shift(
        datetime(2026, 8, 10, 7, 0),
        datetime(2026, 8, 10, 15, 0),
        {date(2026, 8, 10)},
    )
    assert saturday[100] == 8
    assert holiday[100] == 8


def test_names_match_ecuador_order():
    assert names_match("BAQUE RONQUILLO HECTOR LUIS", "Héctor Luis Baque Ronquillo")
    assert names_match("MORAN CEDEÑO JUAN CARLOS", "MORAN CEDENO JUAN CARLOS")
    assert names_match("MALATS UGALDE ERICK JOHANAN", "ERICK JOHANAN MALATS UGALDE")
    assert not names_match("Guido Baque", "BAQUE RONQUILLO HECTOR LUIS")
    assert names_match("Hector Baque", "BAQUE RONQUILLO HECTOR LUIS")
    assert names_match("CARLOS BAQUE", "CARLOS BAQUE")
    assert names_match("ALEXIS GUARANDA", "ALEXISGUARANDA")
    assert not names_match("Guido Baque", "CARLOS BAQUE")
    assert names_match("JOHAN MALATS", "MALATS UGALDE ERICK JOHANAN")
    assert not names_match("BAQUE RONQUILLO HECTOR LUIS", "CASTRO MENDEZ LUIS ALBERTO")


def test_sample_report_hits_payroll_targets():
    report = build_sample_report()
    by_name = {emp.name: emp for emp in report.employees}
    for spec in SAMPLE_TARGETS:
        employee = by_name[spec["name"]]
        assert abs(employee.extra_50 - spec["hours50"]) <= 0.25
        assert abs(employee.extra_25 - spec["hours25"]) <= 0.25
        assert abs(employee.extra_100 - spec["hours100"]) <= 0.25


def test_attendance_rewritten_to_adjusted_rol_hours():
    report = build_sample_report()
    baque_clock = next(emp for emp in report.employees if "BAQUE" in emp.name)
    assert abs(baque_clock.extra_50 - 33.5) <= 0.25
    assert abs(baque_clock.extra_50 + baque_clock.extra_100 - 101) <= 0.25

    roles = process_rol_files(
        [
            (
                "Rol_8_BAQUE RONQUILLO HECTOR LUIS.xlsx",
                create_sample_rol("BAQUE RONQUILLO HECTOR LUIS", "8", BAQUE_INGRESOS),
            ),
            (
                "Rol_8_MALATS UGALDE ERICK JOHANAN.xlsx",
                create_sample_rol("MALATS UGALDE ERICK JOHANAN", "8", MALATS_INGRESOS),
            ),
            (
                "Rol_8_MORAN CEDEÑO JUAN CARLOS.xlsx",
                create_sample_rol(
                    "MORAN CEDEÑO JUAN CARLOS",
                    "8",
                    [
                        ("SUELDO", 480.0),
                        ("HORAS EXTRA (12.00 hrs. al 50%)", 36.9),
                        ("HORAS EXTRA (18.00 hrs. al 25%)", 41.45),
                        ("HORAS EXTRA (10.00 hrs. al 100%)", 41.0),
                        ("Total Ingresos", 599.35),
                    ],
                ),
            ),
        ],
        48,
    )
    apply_roles_to_attendance(report, roles)
    baque = next(emp for emp in report.employees if "BAQUE" in emp.name)
    malats = next(emp for emp in report.employees if "MALATS" in emp.name)
    moran = next(emp for emp in report.employees if "MORAN" in emp.name)

    assert baque.extra_50 == 33.5
    assert baque.extra_100 == 67.5
    assert baque.extra_25 == 0
    assert round(baque.extra_50 + baque.extra_100, 2) == 101
    assert baque.adjusted_to_rol is True

    assert malats.extra_50 == 30.38
    assert malats.extra_100 == 17.62
    assert round(malats.extra_50 + malats.extra_100, 2) == 48

    assert moran.extra_50 == 12
    assert moran.extra_25 == 18
    assert moran.extra_100 == 10

    cruce = reconcile_with_roles(report, roles)
    assert next(row for row in cruce if "BAQUE" in row.employee_name).coincides
    assert next(row for row in cruce if "MALATS" in row.employee_name).coincides
    assert next(row for row in cruce if "MORAN" in row.employee_name).coincides

    report.modified = True
    workbook = load_workbook(BytesIO(build_attendance_workbook(report, cruce)))
    assert "MODIFICADO" in str(workbook["Asistencia"]["A2"].value)
    assert attendance_export_name("ASISTENCIA AGOSTO 2026.pdf") == "ASISTENCIA AGOSTO 2026 MODIFICADO.xlsx"


def test_sample_pdf_roundtrip_and_excel_format():
    pdf = build_sample_pdf()
    assert pdf.startswith(b"%PDF")
    report = parse_attendance_pdf("ASISTENCIA AGOSTO 2026.pdf", pdf)
    assert report.company.startswith("TERMOEK")
    assert len(report.employees) == 5
    baque = next(emp for emp in report.employees if "BAQUE" in emp.name)
    assert abs(baque.extra_50 - 33.5) <= 0.25
    assert abs(baque.extra_100 - 67.5) <= 0.25
    assert baque.extra_25 == 0

    roles = process_rol_files(
        [
            (
                "Rol_8_BAQUE RONQUILLO HECTOR LUIS.xlsx",
                create_sample_rol("BAQUE RONQUILLO HECTOR LUIS", "8", BAQUE_INGRESOS),
            )
        ],
        48,
    )
    apply_roles_to_attendance(report, roles)
    baque = next(emp for emp in report.employees if "BAQUE" in emp.name)
    assert baque.extra_50 == 33.5
    assert baque.extra_100 == 67.5
    cruce = reconcile_with_roles(report, roles)
    assert next(row for row in cruce if "BAQUE" in row.employee_name).coincides

    workbook = load_workbook(BytesIO(build_attendance_workbook(report, cruce)))
    assert workbook.sheetnames == ["Asistencia", "Horas extra", "Cruce con roles"]
    sheet = workbook["Asistencia"]
    assert "TERMOEK" in str(sheet["A1"].value)
    assert sheet["A5"].value.startswith("Empleado:")
    assert sheet["A6"].value == "Fecha"


def test_api_roles_then_modified_asistencia_excel():
    roles = client.post(
        "/api/procesar",
        data={"cap": "48"},
        files=[
            (
                "files",
                (
                    "Rol_8_BAQUE RONQUILLO HECTOR LUIS.xlsx",
                    create_sample_rol("BAQUE RONQUILLO HECTOR LUIS", "8", BAQUE_INGRESOS),
                    XLSX_MIME,
                ),
            ),
            (
                "files",
                (
                    "Rol_8_MALATS UGALDE ERICK JOHANAN.xlsx",
                    create_sample_rol("MALATS UGALDE ERICK JOHANAN", "8", MALATS_INGRESOS),
                    XLSX_MIME,
                ),
            ),
        ],
    )
    assert roles.status_code == 200
    batch_id = roles.json()["batchId"]

    converted = client.post(
        "/api/asistencia",
        data={"batch_id": batch_id},
        files=[("file", ("ASISTENCIA AGOSTO 2026.pdf", build_sample_pdf(), "application/pdf"))],
    )
    assert converted.status_code == 200, converted.text
    payload = converted.json()
    assert payload["employeeCount"] == 5
    assert payload["modified"] is True
    assert payload["downloadName"] == "ASISTENCIA AGOSTO 2026 MODIFICADO.xlsx"

    baque = next(emp for emp in payload["employees"] if "BAQUE" in emp["name"])
    assert baque["extra50"] == 33.5
    assert baque["extra100"] == 67.5
    assert baque["adjustedToRol"] is True
    malats = next(emp for emp in payload["employees"] if "MALATS" in emp["name"])
    assert malats["extra50"] == 30.38
    assert malats["extra100"] == 17.62

    baque_row = next(row for row in payload["reconcile"] if "BAQUE" in row["employeeName"])
    malats_row = next(row for row in payload["reconcile"] if "MALATS" in row["employeeName"])
    assert baque_row["coincides"] is True
    assert malats_row["coincides"] is True

    excel = client.get(f"/api/asistencia/{payload['attendanceId']}.xlsx")
    assert excel.status_code == 200
    assert excel.content[:2] == b"PK"
    assert "ASISTENCIA AGOSTO 2026 MODIFICADO.xlsx" in excel.headers["content-disposition"]
    book = load_workbook(BytesIO(excel.content))
    assert "MODIFICADO" in str(book["Asistencia"]["A2"].value)

    one = client.get(f"/api/asistencia/{payload['attendanceId']}/0.xlsx")
    assert one.status_code == 200
    one_book = load_workbook(BytesIO(one.content))
    assert one_book["Asistencia"]["A5"].value.startswith("Empleado:")
    zip_response = client.get(f"/api/asistencia/{payload['attendanceId']}/operarios.zip")
    assert zip_response.status_code == 200
    with ZipFile(BytesIO(zip_response.content)) as archive:
        assert len(archive.namelist()) == 5


def test_procesar_todo_downloads_rol_and_attendance():
    response = client.post(
        "/api/procesar-todo",
        data={"cap": "48"},
        files=[
            (
                "files",
                (
                    "Rol_8_BAQUE RONQUILLO HECTOR LUIS.xlsx",
                    create_sample_rol("BAQUE RONQUILLO HECTOR LUIS", "8", BAQUE_INGRESOS),
                    XLSX_MIME,
                ),
            ),
            ("attendance", ("ASISTENCIA AGOSTO 2026.pdf", build_sample_pdf(), "application/pdf")),
        ],
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["count"] == 1
    assert payload["changedCount"] == 1
    assert payload["packId"]
    baque = next(line for line in payload["roles"][0]["adjustedLines"] if line["kind"] == "bonificaciones")
    total = next(line for line in payload["roles"][0]["adjustedLines"] if line["kind"] == "total")
    assert baque["amount"] == 350
    assert total["amount"] == 984.98
    assert payload["roles"][0]["meta"]["adjusted_hours"] == 101

    att = payload["attendance"]
    matched = next(emp for emp in att["employees"] if "BAQUE" in emp["name"])
    assert matched["extra50"] == 33.5
    assert matched["extra100"] == 67.5
    assert matched["adjustedToRol"] is True

    rol_xlsx = client.get(f"/api/export/{payload['batchId']}/0.xlsx")
    assert rol_xlsx.status_code == 200
    att_xlsx = client.get(f"/api/asistencia/{payload['attendanceId']}.xlsx")
    assert att_xlsx.status_code == 200
    pack = client.get(f"/api/paquete/{payload['packId']}.zip")
    assert pack.status_code == 200
    with ZipFile(BytesIO(pack.content)) as archive:
        names = archive.namelist()
    assert any(name.startswith("roles/") and name.endswith(".xlsx") for name in names)
    assert any(name.startswith("asistencia/") and "MODIFICADO" in name for name in names)


def test_real_reloj_pdf_reads_event_log():
    candidates = [
        Path(__file__).resolve().parents[1] / "ejemplos" / "ASISTENCIA AGOSTO 2026.pdf",
        Path("/workspace/ejemplos/ASISTENCIA AGOSTO 2026.pdf"),
        Path("/home/ubuntu/.cursor/projects/workspace/uploads/ASISTENCIA_AGOSTO_2026_a90a.pdf"),
    ]
    path = next((p for p in candidates if p.is_file()), None)
    if path is None:
        import pytest

        pytest.skip("No está el PDF real de asistencia de agosto")
    report = parse_attendance_pdf("ASISTENCIA AGOSTO 2026.pdf", path.read_bytes())
    names = [emp.name for emp in report.employees]
    assert any("Guido Baque" == name for name in names)
    assert any("JOHAN MALATS" == name for name in names)
    guido = next(emp for emp in report.employees if emp.name == "Guido Baque")
    paired = [day for day in guido.days if day.clock_in and day.clock_out]
    assert len(paired) >= 8
    night = next(day for day in paired if day.clock_in.hour >= 18)
    assert night.clock_out is not None
    assert night.clock_out.hour <= 8
    assert night.extra_25 > 0
