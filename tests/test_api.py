from io import BytesIO
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from rrhh.excel import BAQUE_INGRESOS, create_sample_rol
from rrhh.web import app

client = TestClient(app)

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def perez_rol() -> bytes:
    return create_sample_rol(
        "PEREZ ANDRADE MARIA JOSE",
        "8",
        [
            ("SUELDO", 520.0),
            ("FONDOS RESERVA", 80.08),
            ("HORAS EXTRA (12.00 hrs. al 50%)", 36.9),
            ("HORAS EXTRA (8.00 hrs. al 100%)", 32.8),
            ("Total Ingresos", 669.78),
        ],
    )


def test_process_and_export_zip():
    baque = create_sample_rol("BAQUE RONQUILLO HECTOR LUIS", "8", BAQUE_INGRESOS)
    response = client.post(
        "/api/procesar",
        data={"cap": "48"},
        files=[
            ("files", ("Rol_8_BAQUE RONQUILLO HECTOR LUIS.xlsx", baque, XLSX_MIME)),
            ("files", ("Rol_8_PEREZ ANDRADE MARIA JOSE.xlsx", perez_rol(), XLSX_MIME)),
        ],
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 2
    assert payload["changedCount"] == 2
    batch_id = payload["batchId"]

    zip_response = client.get(f"/api/export/{batch_id}.zip")
    assert zip_response.status_code == 200
    assert zip_response.headers["content-type"] == "application/zip"
    assert zip_response.content[:2] == b"PK"


def test_batches_accumulate_into_one_zip():
    first = client.post(
        "/api/procesar",
        data={"cap": "48"},
        files=[("files", ("Rol_8_BAQUE.xlsx", create_sample_rol("BAQUE", "8", BAQUE_INGRESOS), XLSX_MIME))],
    ).json()
    assert first["count"] == 1

    second = client.post(
        "/api/procesar",
        data={"cap": "48", "batch_id": first["batchId"]},
        files=[("files", ("Rol_8_PEREZ.xlsx", perez_rol(), XLSX_MIME))],
    ).json()

    assert second["batchId"] == first["batchId"]
    assert second["count"] == 2

    zip_response = client.get(f"/api/export/{second['batchId']}.zip")
    with ZipFile(BytesIO(zip_response.content)) as archive:
        names = archive.namelist()
    assert len(names) == 2


def test_unreadable_file_does_not_break_the_batch():
    broken = b"<html><body><table><tr><td>no soy un excel</td></tr></table></body></html>"
    response = client.post(
        "/api/procesar",
        data={"cap": "48"},
        files=[
            ("files", ("Rol_8_ROTO.xls", broken, "application/vnd.ms-excel")),
            ("files", ("Rol_8_BAQUE.xlsx", create_sample_rol("BAQUE", "8", BAQUE_INGRESOS), XLSX_MIME)),
        ],
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 2
    assert payload["errorCount"] == 1

    roto = next(rol for rol in payload["roles"] if rol["fileName"] == "Rol_8_ROTO.xls")
    assert "no pude leer" in roto["error"].lower()

    zip_response = client.get(f"/api/export/{payload['batchId']}.zip")
    assert zip_response.status_code == 200
    with ZipFile(BytesIO(zip_response.content)) as archive:
        assert len(archive.namelist()) == 1


def test_real_xls_batch_of_sixteen():
    xlwt = pytest.importorskip("xlwt")

    def make_xls(name: str, hours50: float, hours100: float) -> bytes:
        book = xlwt.Workbook()
        sheet = book.add_sheet("Rol")
        bold = xlwt.easyxf("font: name Arial, bold on, height 220")
        body = xlwt.easyxf("font: name Arial, height 200", num_format_str="0.00")
        sheet.write(0, 0, "ROL DE PAGOS", bold)
        sheet.write(1, 0, "Empleado:", body)
        sheet.write(1, 1, name, body)
        sheet.write(3, 1, "INGRESOS", bold)
        rows = [
            ("SUELDO", 492.02),
            ("FONDOS RESERVA", 75.74),
            (f"HORAS EXTRA ({hours50:.2f} hrs. al 50%)", round(hours50 * 3.07, 2)),
            (f"HORAS EXTRA ({hours100:.2f} hrs. al 100%)", round(hours100 * 4.10, 2)),
        ]
        for index, (concept, amount) in enumerate(rows):
            sheet.write(4 + index, 0, concept, body)
            sheet.write(4 + index, 1, amount, body)
        sheet.write(4 + len(rows), 0, "Total Ingresos", bold)
        sheet.write(4 + len(rows), 1, round(sum(a for _, a in rows), 2), bold)
        buffer = BytesIO()
        book.save(buffer)
        return buffer.getvalue()

    files = [
        ("files", (f"Rol_8_EMPLEADO {i}.xls", make_xls(f"EMPLEADO {i}", 30 + i, 60 + i), "application/vnd.ms-excel"))
        for i in range(16)
    ]
    payload = client.post("/api/procesar", data={"cap": "48"}, files=files).json()
    assert payload["count"] == 16
    assert payload["errorCount"] == 0
    assert payload["changedCount"] == 0

    zip_response = client.get(f"/api/export/{payload['batchId']}.zip")
    with ZipFile(BytesIO(zip_response.content)) as archive:
        assert len(archive.namelist()) == 16
