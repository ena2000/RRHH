from fastapi.testclient import TestClient

from rrhh.excel import BAQUE_INGRESOS, create_sample_rol
from rrhh.web import app

client = TestClient(app)


def test_process_and_export_zip():
    baque = create_sample_rol("BAQUE RONQUILLO HECTOR LUIS", "8", BAQUE_INGRESOS)
    perez = create_sample_rol(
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
    response = client.post(
        "/api/procesar",
        data={"cap": "48"},
        files=[
            ("files", ("Rol_8_BAQUE RONQUILLO HECTOR LUIS.xlsx", baque, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
            ("files", ("Rol_8_PEREZ ANDRADE MARIA JOSE.xlsx", perez, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
        ],
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 2
    assert payload["changedCount"] == 1
    batch_id = payload["batchId"]

    zip_response = client.get(f"/api/export/{batch_id}.zip")
    assert zip_response.status_code == 200
    assert zip_response.headers["content-type"] == "application/zip"
    assert zip_response.content[:2] == b"PK"
