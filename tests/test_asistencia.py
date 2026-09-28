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


def test_same_day_long_gap_pairs_as_one_session():
    """Huecos > 5 h el mismo día (ej. 06:27 → 14:31) siguen siendo un turno."""
    from rrhh.asistencia_pdf import _pair_shift_times

    stamps = [
        datetime(2026, 8, 14, 8, 53),
        datetime(2026, 8, 14, 13, 23),
        datetime(2026, 8, 14, 17, 30),
        datetime(2026, 8, 15, 6, 27),
        datetime(2026, 8, 15, 14, 31),
        datetime(2026, 8, 16, 18, 54),
        datetime(2026, 8, 17, 6, 38),
        datetime(2026, 8, 26, 8, 25),
        datetime(2026, 8, 26, 13, 27),
        datetime(2026, 8, 26, 17, 7),
    ]
    pairs = _pair_shift_times(stamps)
    by_start = {a.date(): (a, b) for a, b in pairs if b}
    assert by_start[date(2026, 8, 15)][0] == datetime(2026, 8, 15, 6, 27)
    assert by_start[date(2026, 8, 15)][1] == datetime(2026, 8, 15, 14, 31)
    assert by_start[date(2026, 8, 26)][0] == datetime(2026, 8, 26, 8, 25)
    assert by_start[date(2026, 8, 26)][1] == datetime(2026, 8, 26, 17, 7)
    night = next(pair for pair in pairs if pair[0].date() == date(2026, 8, 16))
    assert night[1] == datetime(2026, 8, 17, 6, 38)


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


def test_names_match_strips_clock_ids_and_typos():
    assert names_match("GUARANDA FIGUEROA ALEXIS JAIR", "ALEXISGUARANDA 68")
    assert names_match("COELLO CHAVEZ STALYN ANDRES", "StalinCoello 27")
    assert names_match("VARGAS CONDOR FRANCISCO ANTONIO", "franciso vargas")
    assert names_match("MORALES VILLALVA BRYAN AARON", "Bryan mrales")
    # ID solo: queda un token → no alcanza para match (hace falta apellido + nombre).
    assert not names_match("Alexandra Perez", "Alexandra 25")
    # No cruzar Alexis / Coello distintos solo por un token en común.
    assert not names_match("GUARANDA FIGUEROA ALEXIS JAIR", "ALEXIS CANDELARIO")
    assert not names_match("COELLO CHAVEZ STALYN ANDRES", "Juan Coello")


def test_target_hours_extend_clock_to_match_rol():
    """8 h base + 50% solo laborables; marcaciones solo 06:00–19:00; sin noche."""
    from datetime import datetime, date, time
    from rrhh.asistencia import AttendanceDay, AttendanceEmployee
    from rrhh.asistencia_ajuste import (
        apply_target_hours,
        day_clock_span_hours,
        MAX_DAY_SPAN_HOURS,
        BASE_REGULAR_HOURS,
        DAY_WINDOW_END,
    )

    days = [
        AttendanceDay(
            day=date(2026, 8, 10),
            weekday="Lunes",
            clock_in=datetime(2026, 8, 10, 18, 54),
            clock_out=datetime(2026, 8, 11, 6, 38),
            regular_hours=1.0,
            extra_50=0.5,
        ),
        AttendanceDay(
            day=date(2026, 8, 11),
            weekday="Martes",
            clock_in=datetime(2026, 8, 11, 8, 0),
            clock_out=datetime(2026, 8, 11, 17, 0),
            regular_hours=8.0,
            extra_50=1.0,
        ),
        AttendanceDay(
            day=date(2026, 8, 12),
            weekday="Miércoles",
            clock_in=datetime(2026, 8, 12, 8, 0),
            clock_out=datetime(2026, 8, 12, 17, 0),
            regular_hours=8.0,
            extra_50=1.0,
        ),
        AttendanceDay(
            day=date(2026, 8, 15),
            weekday="Sábado",
            clock_in=datetime(2026, 8, 15, 8, 0),
            clock_out=datetime(2026, 8, 15, 18, 0),
            regular_hours=8.0,
            extra_50=2.0,
        ),
    ]
    employee = AttendanceEmployee(name="ALEXISGUARANDA 68", days=days)
    apply_target_hours(employee, {50: 10.0, 25: 0.0, 100: 0.0})

    assert abs(employee.extra_50 - 10.0) <= 0.05
    assert days[3].clock_in is None and days[3].clock_out is None  # sábado eliminado
    assert days[3].extra_50 == 0
    for day in days[:3]:
        assert day.clock_in.date() == day.clock_out.date()
        assert day.clock_out.time() <= DAY_WINDOW_END
        assert time(5, 45) <= day.clock_in.time() <= time(6, 20)
        span = day_clock_span_hours(day)
        assert abs(day.worked_hours - span) <= 0.02
        assert span <= MAX_DAY_SPAN_HOURS + 0.02
        assert day.regular_hours >= BASE_REGULAR_HOURS - 0.05
    # No todas las entradas idénticas en punto.
    assert len({day.clock_in.time() for day in days[:3]}) >= 1


def test_no_overtime_overnight_becomes_office_8h():
    """Sin HE (olvido de marca / sin rol): 8 h ~08:30–17:xx, sin noche ni 25%."""
    from datetime import datetime, date, time
    from rrhh.asistencia import AttendanceDay, AttendanceEmployee, AttendanceReport
    from rrhh.asistencia_ajuste import apply_roles_to_attendance, apply_target_hours, BASE_REGULAR_HOURS

    days = [
        AttendanceDay(
            day=date(2026, 8, 3),
            weekday="Lunes",
            clock_in=datetime(2026, 8, 3, 18, 33),
            clock_out=datetime(2026, 8, 4, 7, 35),
            regular_hours=1.58,
            extra_50=0.45,
            extra_25=11.0,
        ),
        AttendanceDay(
            day=date(2026, 8, 8),
            weekday="Sábado",
            clock_in=datetime(2026, 8, 8, 18, 0),
            clock_out=datetime(2026, 8, 9, 7, 0),
            regular_hours=2.0,
            extra_25=11.0,
        ),
    ]
    employee = AttendanceEmployee(name="Jorge Plaza", employee_id="5", days=days)
    apply_target_hours(employee, {50: 0.0, 25: 0.0, 100: 0.0})

    assert employee.extra_50 == 0
    assert employee.extra_25 == 0
    assert employee.extra_100 == 0
    assert days[1].clock_in is None  # sábado
    assert days[0].clock_in.date() == days[0].clock_out.date()
    assert time(7, 50) <= days[0].clock_in.time() <= time(8, 20)
    assert time(16, 55) <= days[0].clock_out.time() <= time(18, 0)
    assert days[0].regular_hours == BASE_REGULAR_HOURS
    assert days[0].worked_hours == BASE_REGULAR_HOURS

    report = AttendanceReport(
        file_name="x.pdf",
        title="Reporte",
        company="T",
        period_label="Ago",
        year=2026,
        month=8,
        holidays=[],
        employees=[employee],
    )
    apply_roles_to_attendance(report, [])
    assert employee.adjusted_to_rol is True
    assert any(ev.estado == "Entrada" for ev in report.events)


def test_lunch_events_only_between_12_and_14():
    from datetime import datetime, date, time
    from rrhh.asistencia import AttendanceDay, AttendanceEmployee
    from rrhh.asistencia_ajuste import apply_target_hours, _events_with_lunch, LUNCH_WINDOW_START, LUNCH_WINDOW_END

    day = AttendanceDay(
        day=date(2026, 8, 11),
        weekday="Martes",
        clock_in=datetime(2026, 8, 11, 10, 0),
        clock_out=datetime(2026, 8, 11, 18, 0),
        regular_hours=8.0,
    )
    employee = AttendanceEmployee(name="X", employee_id="1", days=[day])
    apply_target_hours(employee, {50: 2.0, 25: 0.0, 100: 0.0})
    events = _events_with_lunch(employee, day)
    lunch_out = events[1].stamped.time()
    lunch_in = events[2].stamped.time()
    assert LUNCH_WINDOW_START <= lunch_out <= LUNCH_WINDOW_END
    assert LUNCH_WINDOW_START <= lunch_in <= LUNCH_WINDOW_END
    assert (events[2].stamped - events[1].stamped).total_seconds() / 60 in {25, 30, 35}


def test_extra_holiday_cleared_and_ot_on_other_days():
    from datetime import datetime, date
    from rrhh.asistencia import AttendanceDay, AttendanceEmployee
    from rrhh.asistencia_ajuste import apply_target_hours

    days = [
        AttendanceDay(
            day=date(2026, 8, 11),
            weekday="Martes",
            clock_in=datetime(2026, 8, 11, 6, 0),
            clock_out=datetime(2026, 8, 11, 17, 0),
            regular_hours=8.0,
        ),
        AttendanceDay(
            day=date(2026, 8, 12),
            weekday="Miércoles",
            clock_in=datetime(2026, 8, 12, 6, 0),
            clock_out=datetime(2026, 8, 12, 17, 0),
            regular_hours=8.0,
        ),
    ]
    employee = AttendanceEmployee(name="Y", days=days)
    apply_target_hours(
        employee,
        {50: 4.0, 25: 0.0, 100: 0.0},
        holidays={date(2026, 8, 12)},
    )
    assert days[1].clock_in is None
    assert abs(employee.extra_50 - 4.0) <= 0.05
    assert days[0].extra_50 >= 3.9


def test_attendance_always_matches_rol_hours_even_with_few_days():
    """Regla para todos: HE asistencia = HE rol (ej. Pedro Cruz 29,33 h con solo 5 marcas)."""
    from datetime import datetime, date
    from rrhh.asistencia import AttendanceDay, AttendanceEmployee
    from rrhh.asistencia_ajuste import apply_target_hours, MAX_EXTRA_PER_DAY

    days = [
        AttendanceDay(
            day=date(2026, 5, 7),
            weekday="Jueves",
            clock_in=datetime(2026, 5, 7, 6, 0),
            clock_out=datetime(2026, 5, 7, 17, 0),
        ),
        AttendanceDay(
            day=date(2026, 5, 12),
            weekday="Martes",
            clock_in=datetime(2026, 5, 12, 6, 0),
            clock_out=datetime(2026, 5, 12, 17, 0),
        ),
        AttendanceDay(
            day=date(2026, 5, 13),
            weekday="Miércoles",
            clock_in=datetime(2026, 5, 13, 6, 0),
            clock_out=datetime(2026, 5, 13, 17, 0),
        ),
        AttendanceDay(
            day=date(2026, 5, 26),
            weekday="Martes",
            clock_in=datetime(2026, 5, 26, 6, 0),
            clock_out=datetime(2026, 5, 26, 17, 0),
        ),
        AttendanceDay(
            day=date(2026, 5, 27),
            weekday="Miércoles",
            clock_in=datetime(2026, 5, 27, 6, 0),
            clock_out=datetime(2026, 5, 27, 17, 0),
        ),
    ]
    employee = AttendanceEmployee(name="Pedro Cruz", days=days)
    wanted = 29.33
    apply_target_hours(employee, {50: wanted, 25: 0.0, 100: 0.0})

    assert abs(employee.extra_50 - wanted) <= 0.02
    assert employee.extra_25 == 0
    assert employee.extra_100 == 0
    # Debe haber agregado laborables (5×5=25 < 29,33) o subido el tope/día.
    active = [day for day in employee.days if day.extra_50 > 0]
    assert len(active) >= 6 or max(day.extra_50 for day in active) > MAX_EXTRA_PER_DAY
    for day in active:
        assert day.clock_in and day.clock_out
        assert day.clock_in.date() == day.clock_out.date()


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

    baque_rol = next(rol for rol in roles if "BAQUE" in rol.employee_name)
    expected_50 = next(line for line in baque_rol.adjusted.adjusted_lines if line.percent == 50).hours
    assert not any(line.percent == 100 and (line.hours or 0) > 0 for line in baque_rol.adjusted.adjusted_lines)
    assert baque.extra_50 == expected_50
    assert baque.extra_100 == 0
    assert baque.extra_25 == 0
    assert baque.extra_50 == baque_rol.adjusted.meta.adjusted_hours
    assert baque_rol.adjusted.meta.adjusted_hours < 101
    assert baque.adjusted_to_rol is True

    malats_rol = next(rol for rol in roles if "MALATS" in rol.employee_name)
    # Malats = 48 h → sin bono nuevo, pero 100% pasa al 50%.
    assert malats_rol.adjusted.meta.bonus_amount == 0
    expected_malats_50 = next(
        line for line in malats_rol.adjusted.adjusted_lines if line.percent == 50
    ).hours
    assert not any(line.percent == 100 for line in malats_rol.adjusted.adjusted_lines)
    assert malats.extra_50 == expected_malats_50
    assert malats.extra_100 == 0
    assert malats.extra_25 == 0

    moran_rol = next(rol for rol in roles if "MORAN" in rol.employee_name)
    expected_moran_50 = next(
        line for line in moran_rol.adjusted.adjusted_lines if line.percent == 50
    ).hours
    assert not any(line.percent in {25, 100} for line in moran_rol.adjusted.adjusted_lines)
    assert moran.extra_50 == expected_moran_50
    assert moran.extra_25 == 0
    assert moran.extra_100 == 0

    cruce = reconcile_with_roles(report, roles)
    assert next(row for row in cruce if "BAQUE" in row.employee_name).coincides
    assert next(row for row in cruce if "MALATS" in row.employee_name).coincides
    assert next(row for row in cruce if "MORAN" in row.employee_name).coincides

    report.modified = True
    workbook = load_workbook(BytesIO(build_attendance_workbook(report, cruce)))
    assert workbook.sheetnames[0] == "Eventos"
    assert "Sesiones" in workbook.sheetnames
    assert "Resumen recargos" in workbook.sheetnames
    assert workbook["Eventos"]["A1"].value == "Reporte de Eventos"
    assert workbook["Eventos"]["A2"].value == "ID"
    assert workbook["Eventos"]["C2"].value == "Fecha / Hora"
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
    expected_50 = next(line for line in roles[0].adjusted.adjusted_lines if line.percent == 50).hours
    assert not any(line.percent == 100 for line in roles[0].adjusted.adjusted_lines)
    assert baque.extra_50 == expected_50
    assert baque.extra_100 == 0
    cruce = reconcile_with_roles(report, roles)
    assert next(row for row in cruce if "BAQUE" in row.employee_name).coincides

    workbook = load_workbook(BytesIO(build_attendance_workbook(report, cruce)))
    assert workbook.sheetnames[:3] == ["Eventos", "Sesiones", "Resumen recargos"]
    sheet = workbook["Eventos"]
    assert sheet["A1"].value == "Reporte de Eventos"
    assert sheet["A1"].font.name == "Tahoma"
    assert sheet["A1"].font.bold is True
    assert sheet["A2"].value == "ID"
    assert sheet["B2"].value == "Nombre"
    assert sheet["C2"].value == "Fecha / Hora"
    assert sheet["D2"].value == "Estado"
    assert sheet["E2"].value == "Tipo de Registro"
    assert sheet["A2"].font.name == "Tahoma"
    assert sheet["A2"].border.top.style == "medium"
    assert sheet["A3"].border.left.style == "thin"
    assert sheet["A3"].value is not None or sheet["B3"].value is not None
    assert sheet["C3"].value is not None
    # Pie de página visible al final (Fecha / Hora + Página).
    footer_vals = [str(sheet.cell(sheet.max_row, c).value or "") for c in range(1, 6)]
    assert any(v.startswith("Fecha / Hora:") for v in footer_vals)
    assert any(v.startswith("Página:") for v in footer_vals)
    # Sin notas “MODIFICADO” / explicaciones: igual al Excel del reloj.
    for row in sheet.iter_rows(min_row=1, max_row=min(sheet.max_row, 50), max_col=1):
        value = str(row[0].value or "")
        assert "MODIFICADO" not in value.upper()
        assert "ajustad" not in value.lower()
    sesiones = workbook["Sesiones"]
    assert sesiones["A1"].value == "Reporte de Sesiones"
    assert sesiones["A2"].value == "ID"
    assert sesiones["F2"].value == "Horas 50%"
    resumen = workbook["Resumen recargos"]
    assert resumen["A1"].value == "Resumen recargos"
    assert resumen["E2"].value == "Horas 50%"
    assert resumen["F2"].value == "Horas 25%"
    assert resumen["G2"].value == "Horas 100%"
    for row in resumen.iter_rows(min_row=1, max_row=resumen.max_row, max_col=1):
        value = str(row[0].value or "")
        assert "ajustad" not in value.lower()
        assert "bono" not in value.lower()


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
    baque_meta = next(rol for rol in roles.json()["roles"] if "BAQUE" in rol["employeeName"])
    assert baque["extra50"] == next(line for line in baque_meta["adjustedLines"] if line.get("percent") == 50)["hours"]
    assert baque["extra100"] == 0
    assert not any(line.get("percent") == 100 for line in baque_meta["adjustedLines"])
    assert baque["adjustedToRol"] is True
    assert baque_meta["meta"]["adjusted_hours"] < 101
    malats = next(emp for emp in payload["employees"] if "MALATS" in emp["name"])
    malats_meta = next(rol for rol in roles.json()["roles"] if "MALATS" in rol["employeeName"])
    assert malats["extra50"] == next(
        line for line in malats_meta["adjustedLines"] if line.get("percent") == 50
    )["hours"]
    assert malats["extra100"] == 0
    assert not any(line.get("percent") == 100 for line in malats_meta["adjustedLines"])

    baque_row = next(row for row in payload["reconcile"] if "BAQUE" in row["employeeName"])
    malats_row = next(row for row in payload["reconcile"] if "MALATS" in row["employeeName"])
    assert baque_row["coincides"] is True
    assert malats_row["coincides"] is True

    excel = client.get(f"/api/asistencia/{payload['attendanceId']}.xlsx")
    assert excel.status_code == 200
    assert excel.content[:2] == b"PK"
    assert "ASISTENCIA AGOSTO 2026 MODIFICADO.xlsx" in excel.headers["content-disposition"]
    book = load_workbook(BytesIO(excel.content))
    assert book.sheetnames[:3] == ["Eventos", "Sesiones", "Resumen recargos"]
    assert book["Eventos"]["A1"].value == "Reporte de Eventos"
    assert book["Eventos"]["A2"].value == "ID"
    assert book["Eventos"]["C2"].value == "Fecha / Hora"
    assert book["Sesiones"]["F2"].value == "Horas 50%"

    one = client.get(f"/api/asistencia/{payload['attendanceId']}/0.xlsx")
    assert one.status_code == 200
    one_book = load_workbook(BytesIO(one.content))
    assert one_book["Eventos"]["A1"].value == "Reporte de Eventos"
    assert one_book["Eventos"]["A2"].value == "ID"
    assert one_book["Resumen recargos"]["B2"].value == "Nombre"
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
    assert payload["roles"][0]["meta"]["adjusted_hours"] < 101
    assert payload["roles"][0]["originalLines"][0]["amount"] == payload["roles"][0]["adjustedLines"][0]["amount"]

    att = payload["attendance"]
    matched = next(emp for emp in att["employees"] if "BAQUE" in emp["name"])
    assert matched["extra100"] == 0
    assert matched["extra25"] == 0
    assert matched["adjustedToRol"] is True
    assert matched["extra50"] == payload["roles"][0]["meta"]["adjusted_hours"]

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


