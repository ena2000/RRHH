from rrhh.models import IncomeLine
from rrhh.filename import parse_employee_from_filename
from rrhh.parse import parse_income_grid, parse_overtime_detail
from rrhh.redistribute import (
    DEFAULT_OVERTIME_CAP,
    TEST_BONUS_AMOUNT,
    income_sum_excluding_total,
    qualifies_for_test_bonus,
    redistribute_overtime,
)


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


def test_baque_bonus_compensates_hours_same_total():
    from rrhh.models import CellRef

    lines = baque_lines()
    lines[3].concept_cell = CellRef(7, 0)
    lines[3].amount_cell = CellRef(7, 1)
    lines[4].concept_cell = CellRef(8, 0)
    lines[4].amount_cell = CellRef(8, 1)

    result = redistribute_overtime(lines, DEFAULT_OVERTIME_CAP, "HECTOR BAQUE")
    assert result.meta.changed is True
    assert result.meta.original_hours == 101
    assert result.meta.adjusted_hours == 101
    assert result.meta.bonus_amount == TEST_BONUS_AMOUNT
    assert result.meta.original_overtime_amount == 379.78

    bonus = next(line for line in result.adjusted_lines if line.kind == "bonificaciones")
    total = next(line for line in result.adjusted_lines if line.kind == "total")
    adjusted_50 = next(line for line in result.adjusted_lines if line.percent == 50)
    adjusted_100 = next(line for line in result.adjusted_lines if line.percent == 100)
    unlabeled = next(line for line in result.adjusted_lines if line.kind == "horas_extra")
    sueldo = next(line for line in result.adjusted_lines if line.kind == "sueldo")
    fondos = next(line for line in result.adjusted_lines if line.kind == "fondos_reserva")

    assert bonus.amount == 350
    assert total.amount == 984.98
    assert adjusted_50.hours == 33.5
    assert adjusted_100.hours == 67.5
    assert income_sum_excluding_total(result.adjusted_lines) == 984.98
    assert round(sueldo.amount + unlabeled.amount + fondos.amount + adjusted_50.amount + adjusted_100.amount + bonus.amount, 2) == 984.98
    assert sueldo.amount < 492.02
    assert fondos.amount < 75.74


def test_under_cap_unchanged():
    lines = [
        IncomeLine("SUELDO", 500, "sueldo"),
        IncomeLine("HORAS EXTRA (10.00 hrs. al 50%)", 30, "horas_extra_detalle", hours=10, percent=50),
        IncomeLine("HORAS EXTRA (20.00 hrs. al 100%)", 80, "horas_extra_detalle", hours=20, percent=100),
        IncomeLine("Total Ingresos", 610, "total"),
    ]
    result = redistribute_overtime(lines, 48)
    assert result.meta.changed is False
    assert not any(line.kind == "bonificaciones" for line in result.adjusted_lines)


def test_other_operators_do_not_get_the_test_bonus():
    lines = [
        IncomeLine("SUELDO", 400, "sueldo"),
        IncomeLine("HORAS EXTRA (50.00 hrs. al 50%)", 250, "horas_extra_detalle", hours=50, percent=50),
        IncomeLine("HORAS EXTRA (12.00 hrs. al 100%)", 120, "horas_extra_detalle", hours=12, percent=100),
        IncomeLine("Total Ingresos", 770, "total"),
    ]
    result = redistribute_overtime(lines, 48, "PEREZ ANDRADE MARIA JOSE")
    assert result.meta.changed is False
    assert not any(line.kind == "bonificaciones" for line in result.adjusted_lines)


def test_four_operators_qualify_for_350():
    assert qualifies_for_test_bonus("CARLOS BAQUE")
    assert qualifies_for_test_bonus("Guido Baque")
    assert qualifies_for_test_bonus("BAQUE RONQUILLO HECTOR LUIS")
    assert qualifies_for_test_bonus("ALEXISGUARANDA")
    assert not qualifies_for_test_bonus("PEREZ ANDRADE MARIA JOSE")
    assert not qualifies_for_test_bonus("Marco Baque")


def test_guido_gets_350_and_other_rubros_keep_hours():
    lines = [
        IncomeLine("SUELDO", 492.02, "sueldo"),
        IncomeLine("FONDOS RESERVA", 75.74, "fondos_reserva"),
        IncomeLine("HORAS EXTRA (2.55 hrs. al 50%)", 7.84, "horas_extra_detalle", hours=2.55, percent=50),
        IncomeLine("HORAS EXTRA (84.82 hrs. al 25%)", 217.35, "horas_extra_detalle", hours=84.82, percent=25),
        IncomeLine("HORAS EXTRA (12.33 hrs. al 100%)", 50.55, "horas_extra_detalle", hours=12.33, percent=100),
        IncomeLine("Total Ingresos", 843.50, "total"),
    ]
    result = redistribute_overtime(lines, 48, "GUIDO BAQUE")
    bonus = next(line for line in result.adjusted_lines if line.kind == "bonificaciones")
    total = next(line for line in result.adjusted_lines if line.kind == "total")
    assert bonus.amount == 350
    assert total.amount == 843.50
    assert next(line for line in result.adjusted_lines if line.percent == 25).hours == 84.82
    assert income_sum_excluding_total(result.adjusted_lines) == 843.50


def test_carlos_gets_350_even_if_under_48_hours():
    lines = [
        IncomeLine("SUELDO", 492.02, "sueldo"),
        IncomeLine("FONDOS RESERVA", 75.74, "fondos_reserva"),
        IncomeLine("HORAS EXTRA (1.32 hrs. al 50%)", 4.06, "horas_extra_detalle", hours=1.32, percent=50),
        IncomeLine("HORAS EXTRA (5.00 hrs. al 25%)", 12.81, "horas_extra_detalle", hours=5.0, percent=25),
        IncomeLine("HORAS EXTRA (14.55 hrs. al 100%)", 59.66, "horas_extra_detalle", hours=14.55, percent=100),
        IncomeLine("Total Ingresos", 644.29, "total"),
    ]
    result = redistribute_overtime(lines, 48, "CARLOS BAQUE")
    assert result.meta.changed is True
    assert next(line for line in result.adjusted_lines if line.kind == "bonificaciones").amount == 350
    assert next(line for line in result.adjusted_lines if line.kind == "total").amount == 644.29
    assert next(line for line in result.adjusted_lines if line.percent == 100).hours == 14.55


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
