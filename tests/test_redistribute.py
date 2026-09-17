from rrhh.models import IncomeLine
from rrhh.filename import parse_employee_from_filename
from rrhh.parse import parse_income_grid, parse_overtime_detail
from rrhh.redistribute import DEFAULT_OVERTIME_CAP, income_sum_excluding_total, redistribute_overtime


def baque_lines():
    return [
        IncomeLine("SUELDO", 492.02, "sueldo"),
        IncomeLine("HORAS EXTRA", 37.44, "horas_extra"),
        IncomeLine("FONDOS RESERVA", 75.74, "fondos_reserva"),
        IncomeLine(
            "HORAS EXTRA (33.50 hrs. al 50%)",
            103.02,
            "horas_extra_detalle",
            hours=33.5,
            percent=50,
            hours_separator=".",
            concept_cell=None,
            amount_cell=None,
        ),
        IncomeLine(
            "HORAS EXTRA (67.50 hrs. al 100%)",
            276.76,
            "horas_extra_detalle",
            hours=67.5,
            percent=100,
            hours_separator=".",
        ),
        IncomeLine("Total Ingresos", 984.98, "total"),
    ]


def test_baque_split_without_changing_total():
    from rrhh.models import CellRef

    lines = baque_lines()
    lines[3].concept_cell = CellRef(7, 0)
    lines[3].amount_cell = CellRef(7, 1)
    lines[4].concept_cell = CellRef(8, 0)
    lines[4].amount_cell = CellRef(8, 1)

    result = redistribute_overtime(lines, DEFAULT_OVERTIME_CAP)
    assert result.meta.changed is True
    assert result.meta.original_hours == 101
    assert result.meta.adjusted_hours == 48
    assert result.meta.original_overtime_amount == 379.78

    adjusted_50 = next(line for line in result.adjusted_lines if line.percent == 50)
    adjusted_100 = next(line for line in result.adjusted_lines if line.percent == 100)
    bonus = next(line for line in result.adjusted_lines if line.kind == "bonificaciones")
    total = next(line for line in result.adjusted_lines if line.kind == "total")
    unlabeled = next(line for line in result.adjusted_lines if line.kind == "horas_extra")

    assert adjusted_50.hours == 33.5
    assert adjusted_50.amount == 103.02
    assert adjusted_50.concept == "HORAS EXTRA (33.50 hrs. al 50%)"
    assert adjusted_100.hours == 14.5
    assert adjusted_100.amount == 59.45
    assert adjusted_100.concept == "HORAS EXTRA (14.50 hrs. al 100%)"
    assert bonus.amount == 217.31
    assert unlabeled.amount == 37.44
    assert total.amount == 984.98
    assert result.adjusted_lines.index(bonus) == result.adjusted_lines.index(adjusted_100) + 1
    assert result.meta.bonus_amount + result.meta.adjusted_overtime_amount == 379.78
    assert income_sum_excluding_total(result.adjusted_lines) == 984.98


def test_under_cap_unchanged():
    lines = [
        IncomeLine("SUELDO", 500, "sueldo"),
        IncomeLine("HORAS EXTRA (10.00 hrs. al 50%)", 30, "horas_extra_detalle", hours=10, percent=50),
        IncomeLine("HORAS EXTRA (20.00 hrs. al 100%)", 80, "horas_extra_detalle", hours=20, percent=100),
        IncomeLine("Total Ingresos", 610, "total"),
    ]
    result = redistribute_overtime(lines, 48)
    assert result.meta.changed is False


def test_fifty_percent_fills_cap():
    from rrhh.models import CellRef

    lines = [
        IncomeLine("SUELDO", 400, "sueldo"),
        IncomeLine(
            "HORAS EXTRA (50.00 hrs. al 50%)",
            150,
            "horas_extra_detalle",
            hours=50,
            percent=50,
            concept_cell=CellRef(4, 0),
        ),
        IncomeLine(
            "HORAS EXTRA (12.00 hrs. al 100%)",
            48,
            "horas_extra_detalle",
            hours=12,
            percent=100,
            concept_cell=CellRef(5, 0),
        ),
        IncomeLine("Total Ingresos", 598, "total"),
    ]
    result = redistribute_overtime(lines, 48)
    assert not any(line.percent == 100 for line in result.adjusted_lines)
    assert next(line for line in result.adjusted_lines if line.percent == 50).hours == 48
    assert result.meta.bonus_amount > 0
    assert income_sum_excluding_total(result.adjusted_lines) == 598


def test_existing_bonus_is_increased():
    lines = [
        IncomeLine("SUELDO", 400, "sueldo"),
        IncomeLine("HORAS EXTRA (60.00 hrs. al 100%)", 240, "horas_extra_detalle", hours=60, percent=100),
        IncomeLine("BONIFICACIONES", 10, "bonificaciones"),
        IncomeLine("Total Ingresos", 650, "total"),
    ]
    result = redistribute_overtime(lines, 48)
    bonuses = [line for line in result.adjusted_lines if line.kind == "bonificaciones"]
    assert len(bonuses) == 1
    assert bonuses[0].amount == 58
    assert income_sum_excluding_total(result.adjusted_lines) == 650


def test_parse_overtime_detail_dot_and_comma():
    assert parse_overtime_detail("HORAS EXTRA (33.50 hrs. al 50%)") == {
        "hours": 33.5,
        "percent": 50,
        "hours_separator": ".",
    }
    assert parse_overtime_detail("HORAS EXTRAS (67,50 hrs al 100%)") == {
        "hours": 67.5,
        "percent": 100,
        "hours_separator": ",",
    }


def test_parse_income_grid():
    grid = [
        ["ROL DE PAGOS", None, "MES 8"],
        ["Empleado:", "BAQUE RONQUILLO HECTOR LUIS"],
        [],
        [None, "INGRESOS"],
        ["SUELDO", 492.02],
        ["HORAS EXTRA", 37.44],
        ["FONDOS RESERVA", 75.74],
        ["HORAS EXTRA (33.50 hrs. al 50%)", 103.02],
        ["HORAS EXTRA (67.50 hrs. al 100%)", 276.76],
        ["Total Ingresos", 984.98],
    ]
    lines = parse_income_grid(grid)
    assert [line.concept for line in lines] == [
        "SUELDO",
        "HORAS EXTRA",
        "FONDOS RESERVA",
        "HORAS EXTRA (33.50 hrs. al 50%)",
        "HORAS EXTRA (67.50 hrs. al 100%)",
        "Total Ingresos",
    ]
    assert lines[-1].kind == "total"
    assert next(line for line in lines if line.concept == "FONDOS RESERVA").kind == "fondos_reserva"
    assert next(line for line in lines if line.kind == "horas_extra_detalle").hours == 33.5


def test_filename():
    assert (
        parse_employee_from_filename("Rol_8_BAQUE RONQUILLO HECTOR LUIS.xls")
        == "BAQUE RONQUILLO HECTOR LUIS"
    )
