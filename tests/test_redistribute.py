from rrhh.models import IncomeLine
from rrhh.filename import parse_employee_from_filename
from rrhh.parse import parse_income_grid, parse_overtime_detail
from rrhh.redistribute import (
    CAP_BONUS_AMOUNT,
    DEFAULT_OVERTIME_CAP,
    FONDOS_RESERVA_RATE,
    TEST_BONUS_AMOUNT,
    income_sum_excluding_total,
    qualifies_for_test_bonus,
    redistribute_overtime,
)


def assert_fondos_formula(lines, *, tol: float = 0.03):
    fondos = next((line for line in lines if line.kind == "fondos_reserva"), None)
    if fondos is None:
        return
    sueldo = sum(line.amount for line in lines if line.kind == "sueldo")
    bonus = sum(line.amount for line in lines if line.kind == "bonificaciones")
    he = sum(
        line.amount
        for line in lines
        if line.kind in {"horas_extra", "horas_extra_detalle"}
    )
    expected = round((sueldo + bonus + he) * FONDOS_RESERVA_RATE, 2)
    if he <= 0.005:
        assert fondos.amount >= 0
        return
    assert abs(fondos.amount - expected) <= tol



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


def test_baque_bonus_keeps_sueldo_and_recalculates_detail_hours():
    from rrhh.models import CellRef

    lines = baque_lines()
    lines[3].concept_cell = CellRef(7, 0)
    lines[3].amount_cell = CellRef(7, 1)
    lines[4].concept_cell = CellRef(8, 0)
    lines[4].amount_cell = CellRef(8, 1)

    result = redistribute_overtime(lines, DEFAULT_OVERTIME_CAP, "HECTOR BAQUE")
    assert result.meta.changed is True
    assert result.meta.original_hours == 101
    assert result.meta.bonus_amount == TEST_BONUS_AMOUNT
    assert result.meta.original_overtime_amount == 379.78
    assert result.meta.adjusted_hours < 101

    bonus = next(line for line in result.adjusted_lines if line.kind == "bonificaciones")
    total = next(line for line in result.adjusted_lines if line.kind == "total")
    adjusted_50 = next(line for line in result.adjusted_lines if line.percent == 50)
    sueldo = next(line for line in result.adjusted_lines if line.kind == "sueldo")
    fondos = next(line for line in result.adjusted_lines if line.kind == "fondos_reserva")

    assert bonus.amount == 350
    assert total.amount == 984.98
    assert sueldo.amount == 492.02
    assert not any(line.kind == "horas_extra" for line in result.adjusted_lines)
    assert not any(line.percent == 100 for line in result.adjusted_lines)
    assert_fondos_formula(result.adjusted_lines)
    assert adjusted_50.amount > 0
    assert adjusted_50.hours > 0
    assert "50%" in adjusted_50.concept
    rate_50 = (492.02 / 240) * 1.5
    assert abs(adjusted_50.hours - adjusted_50.amount / rate_50) <= 0.02
    assert income_sum_excluding_total(result.adjusted_lines) == 984.98
    assert round(
        sueldo.amount + fondos.amount + adjusted_50.amount + bonus.amount,
        2,
    ) == 984.98


def test_under_cap_collapses_to_50_only():
    lines = [
        IncomeLine("SUELDO", 500, "sueldo"),
        IncomeLine("HORAS EXTRA (10.00 hrs. al 50%)", 30, "horas_extra_detalle", hours=10, percent=50),
        IncomeLine("HORAS EXTRA (20.00 hrs. al 100%)", 80, "horas_extra_detalle", hours=20, percent=100),
        IncomeLine("Total Ingresos", 610, "total"),
    ]
    result = redistribute_overtime(lines, 48)
    assert result.meta.changed is True
    assert result.meta.bonus_amount == 0
    assert not any(line.kind == "bonificaciones" for line in result.adjusted_lines)
    assert not any(line.percent == 100 for line in result.adjusted_lines)
    line_50 = next(line for line in result.adjusted_lines if line.percent == 50)
    assert_fondos_formula(result.adjusted_lines)
    rate_50 = (500 / 240) * 1.5
    assert abs(line_50.hours - line_50.amount / rate_50) <= 0.02
    assert income_sum_excluding_total(result.adjusted_lines) == 610
    # Sin fondos en el original → no se inventan; todo el monto de extras queda en 50%.
    assert not any(line.kind == "fondos_reserva" for line in result.adjusted_lines)
    assert abs(line_50.amount - 110) <= 0.02


def test_other_operators_over_48h_get_250():
    lines = [
        IncomeLine("SUELDO", 400, "sueldo"),
        IncomeLine("FONDOS RESERVA", 50, "fondos_reserva"),
        IncomeLine("HORAS EXTRA (50.00 hrs. al 50%)", 250, "horas_extra_detalle", hours=50, percent=50),
        IncomeLine("HORAS EXTRA (12.00 hrs. al 100%)", 120, "horas_extra_detalle", hours=12, percent=100),
        IncomeLine("Total Ingresos", 820, "total"),
    ]
    result = redistribute_overtime(lines, 48, "PEREZ ANDRADE MARIA JOSE")
    assert result.meta.changed is True
    assert result.meta.original_hours == 62
    assert result.meta.bonus_amount == CAP_BONUS_AMOUNT
    bonus = next(line for line in result.adjusted_lines if line.kind == "bonificaciones")
    assert bonus.amount == 250
    assert next(line for line in result.adjusted_lines if line.kind == "sueldo").amount == 400
    line_50 = next(line for line in result.adjusted_lines if line.percent == 50)
    assert not any(line.percent == 100 for line in result.adjusted_lines)
    assert line_50.amount > 0
    assert line_50.hours > 0
    assert income_sum_excluding_total(result.adjusted_lines) == 820


def test_merchan_bonus_falls_back_to_150_keeps_rest():
    """Caso especial: >48 h pero $250 no cabe → $150; fondos y HE se quedan."""
    from rrhh.redistribute import SPECIAL_CASE_BONUS_AMOUNT

    lines = [
        IncomeLine("SUELDO", 482.0, "sueldo"),
        IncomeLine("FONDOS RESERVA", 54.62, "fondos_reserva"),
        IncomeLine(
            "HORAS EXTRA (52.33 hrs. al 50%)",
            157.64,
            "horas_extra_detalle",
            hours=52.33,
            percent=50,
        ),
        IncomeLine(
            "HORAS EXTRA (4.00 hrs. al 100%)",
            16.07,
            "horas_extra_detalle",
            hours=4.0,
            percent=100,
        ),
        IncomeLine("Total Ingresos", 710.33, "total"),
    ]
    result = redistribute_overtime(lines, 48, "MERCHAN TOALA KEVIN ANDRES")
    assert result.meta.changed is True
    assert result.meta.original_hours == 56.33
    assert result.meta.bonus_amount == SPECIAL_CASE_BONUS_AMOUNT
    bonus = next(line for line in result.adjusted_lines if line.kind == "bonificaciones")
    assert bonus.amount == 150
    assert next(line for line in result.adjusted_lines if line.kind == "sueldo").amount == 482
    fondos = next(line for line in result.adjusted_lines if line.kind == "fondos_reserva")
    assert fondos.amount > 0
    line_50 = next(line for line in result.adjusted_lines if line.percent == 50)
    assert line_50.amount > 0
    assert line_50.hours > 0
    assert_fondos_formula(result.adjusted_lines)
    assert income_sum_excluding_total(result.adjusted_lines) == 710.33
    assert "Caso especial" in result.meta.note
    assert "$150" in result.meta.note

def test_other_operators_under_48h_collapse_to_50_no_bonus():
    lines = [
        IncomeLine("SUELDO", 400, "sueldo"),
        IncomeLine("HORAS EXTRA (20.00 hrs. al 50%)", 100, "horas_extra_detalle", hours=20, percent=50),
        IncomeLine("HORAS EXTRA (10.00 hrs. al 100%)", 80, "horas_extra_detalle", hours=10, percent=100),
        IncomeLine("Total Ingresos", 580, "total"),
    ]
    result = redistribute_overtime(lines, 48, "PEREZ ANDRADE MARIA JOSE")
    assert result.meta.changed is True
    assert result.meta.bonus_amount == 0
    assert not any(line.kind == "bonificaciones" for line in result.adjusted_lines)
    assert not any(line.percent == 100 for line in result.adjusted_lines)
    line_50 = next(line for line in result.adjusted_lines if line.percent == 50)
    assert_fondos_formula(result.adjusted_lines)
    rate_50 = (400 / 240) * 1.5
    assert abs(line_50.hours - line_50.amount / rate_50) <= 0.02
    assert income_sum_excluding_total(result.adjusted_lines) == 580
    assert not any(line.kind == "fondos_reserva" for line in result.adjusted_lines)
    assert abs(line_50.amount - 180) <= 0.02


def test_four_operators_qualify_for_350():
    assert qualifies_for_test_bonus("CARLOS BAQUE")
    assert qualifies_for_test_bonus("Guido Baque")
    assert qualifies_for_test_bonus("BAQUE RONQUILLO HECTOR LUIS")
    assert qualifies_for_test_bonus("ALEXISGUARANDA")
    assert not qualifies_for_test_bonus("PEREZ ANDRADE MARIA JOSE")
    assert not qualifies_for_test_bonus("Marco Baque")


def test_guido_gets_350_keeps_sueldo_and_updates_hours():
    lines = [
        IncomeLine("SUELDO", 492.02, "sueldo"),
        IncomeLine("FONDOS RESERVA", 75.74, "fondos_reserva"),
        IncomeLine("HORAS EXTRA (2.55 hrs. al 50%)", 7.84, "horas_extra_detalle", hours=2.55, percent=50),
        IncomeLine("HORAS EXTRA (84.82 hrs. al 25%)", 217.35, "horas_extra_detalle", hours=84.82, percent=25),
        IncomeLine("HORAS EXTRA (12.33 hrs. al 100%)", 50.55, "horas_extra_detalle", hours=12.33, percent=100),
        # Total alto: debe caber $350 con fondos×0.0833.
        IncomeLine("Total Ingresos", 980.0, "total"),
    ]
    result = redistribute_overtime(lines, 48, "GUIDO BAQUE")
    bonus = next(line for line in result.adjusted_lines if line.kind == "bonificaciones")
    total = next(line for line in result.adjusted_lines if line.kind == "total")
    sueldo = next(line for line in result.adjusted_lines if line.kind == "sueldo")
    line_50 = next((line for line in result.adjusted_lines if line.percent == 50), None)
    assert bonus.amount == 350
    assert total.amount == 980.0
    assert sueldo.amount == 492.02
    assert not any(line.percent in {25, 100} for line in result.adjusted_lines)
    assert_fondos_formula(result.adjusted_lines)
    if line_50 is not None:
        assert line_50.amount > 0
        assert line_50.hours > 0
    assert income_sum_excluding_total(result.adjusted_lines) == 980.0


def test_carlos_gets_350_and_hours_follow_amounts_under_48():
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
    # Con fondos: máx ≈ $102.73 (< $350). $200 tampoco cabría.
    assert abs(result.meta.bonus_amount - 102.73) <= 0.05
    assert next(line for line in result.adjusted_lines if line.kind == "bonificaciones").amount == result.meta.bonus_amount
    assert next(line for line in result.adjusted_lines if line.kind == "total").amount == 644.29
    assert next(line for line in result.adjusted_lines if line.kind == "sueldo").amount == 492.02
    assert income_sum_excluding_total(result.adjusted_lines) == 644.29
    assert "Caso especial" in result.meta.note
    assert_fondos_formula(result.adjusted_lines)
    assert not any(line.percent in {25, 100} for line in result.adjusted_lines)


def test_guaranda_horas_extra_sin_pct_moves_to_50():
    """HORAS EXTRA sin % (=25%) + detalle → solo 50%; bono $350; Total fijo."""
    lines = [
        IncomeLine("SUELDO", 492.02, "sueldo"),
        IncomeLine("HORAS EXTRA", 49.92, "horas_extra"),
        IncomeLine("HORAS EXTRA (36.00 hrs. al 50%)", 110.70, "horas_extra_detalle", hours=36, percent=50),
        IncomeLine("HORAS EXTRA (80.00 hrs. al 100%)", 328.01, "horas_extra_detalle", hours=80, percent=100),
        IncomeLine("Total Ingresos", 980.65, "total"),
    ]
    result = redistribute_overtime(lines, 48, "GUARANDA FIGUEROA ALEXIS JAIR")
    sueldo = next(line for line in result.adjusted_lines if line.kind == "sueldo")
    line_50 = next(line for line in result.adjusted_lines if line.percent == 50)
    bonus = next(line for line in result.adjusted_lines if line.kind == "bonificaciones")
    assert sueldo.amount == 492.02
    assert not any(line.kind == "horas_extra" for line in result.adjusted_lines)
    assert not any(line.percent == 100 for line in result.adjusted_lines)
    assert bonus.amount == 350
    assert_fondos_formula(result.adjusted_lines)
    # Sin fondos en el original → no se agregan; sobrante flexible queda en HE 50%.
    assert not any(line.kind == "fondos_reserva" for line in result.adjusted_lines)
    assert abs(line_50.amount - 138.63) <= 0.02
    rate_50 = (492.02 / 240) * 1.5
    assert abs(line_50.hours - line_50.amount / rate_50) <= 0.02
    assert abs(line_50.hours - 45.08) <= 0.05
    assert income_sum_excluding_total(result.adjusted_lines) == 980.65


def test_screenshot_case_keeps_sueldo_and_horas_extra_label():
    lines = [
        IncomeLine("SUELDO", 492.02, "sueldo"),
        IncomeLine("HORAS EXTRA", 49.92, "horas_extra"),
        IncomeLine("HORAS EXTRA (36.00 hrs. al 50%)", 110.70, "horas_extra_detalle", hours=36, percent=50),
        IncomeLine("HORAS EXTRA (80.00 hrs. al 100%)", 328.01, "horas_extra_detalle", hours=80, percent=100),
        IncomeLine("Total Ingresos", 980.65, "total"),
    ]
    result = redistribute_overtime(lines, 48, "GUIDO BAQUE")
    sueldo = next(line for line in result.adjusted_lines if line.kind == "sueldo")
    line_50 = next(line for line in result.adjusted_lines if line.percent == 50)
    bonus = next(line for line in result.adjusted_lines if line.kind == "bonificaciones")
    assert sueldo.amount == 492.02
    assert not any(line.kind == "horas_extra" for line in result.adjusted_lines)
    assert not any(line.percent == 100 for line in result.adjusted_lines)
    assert bonus.amount == 350
    assert not any(line.kind == "fondos_reserva" for line in result.adjusted_lines)
    assert abs(line_50.amount - 138.63) <= 0.02
    rate_50 = (492.02 / 240) * 1.5
    assert abs(line_50.hours - line_50.amount / rate_50) <= 0.02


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


def test_hourly_rates_from_sueldo_482():
    """Sueldo 482 → $2.008333/h; 25%=$2.51, 50%=$3.01, 100%=$4.02."""
    from rrhh.redistribute import OVERTIME_RATE_FACTOR, _hourly_cost_from_sueldo, _overtime_hour_rate

    lines = [
        IncomeLine("SUELDO", 482.0, "sueldo"),
        IncomeLine("HORAS EXTRA (10.00 hrs. al 25%)", 25.10, "horas_extra_detalle", hours=10, percent=25),
        IncomeLine("HORAS EXTRA (20.00 hrs. al 50%)", 60.25, "horas_extra_detalle", hours=20, percent=50),
        IncomeLine("HORAS EXTRA (15.00 hrs. al 100%)", 60.25, "horas_extra_detalle", hours=15, percent=100),
        IncomeLine("Total Ingresos", 627.60, "total"),
    ]
    cost = _hourly_cost_from_sueldo(lines)
    assert abs(cost - 2.008333) < 1e-5
    assert abs(_overtime_hour_rate(25, cost, lines[1]) - 2.510416) < 1e-3
    assert abs(_overtime_hour_rate(50, cost, lines[2]) - 3.0125) < 1e-3
    assert abs(_overtime_hour_rate(100, cost, lines[3]) - 4.016666) < 1e-3
    assert OVERTIME_RATE_FACTOR[25] == 1.25
    assert OVERTIME_RATE_FACTOR[50] == 1.50
    assert OVERTIME_RATE_FACTOR[100] == 2.00

    result = redistribute_overtime(lines, 48, "CARLOS BAQUE")
    # 627.60 − 482 = 145.60 < 350 → bono limitado.
    assert abs(result.meta.bonus_amount - 145.60) <= 0.02
    assert income_sum_excluding_total(result.adjusted_lines) == 627.60
    assert not any(line.percent in {25, 100} for line in result.adjusted_lines)
    line_50 = next((line for line in result.adjusted_lines if line.percent == 50), None)
    # Cupo flexible 0 → sin línea de extras.
    if line_50 is not None:
        rate_50 = cost * 1.50
        assert abs(line_50.hours - line_50.amount / rate_50) <= 0.02
    else:
        assert result.meta.adjusted_hours == 0


def test_munoz_250_collapses_all_detail_to_50():
    lines = [
        IncomeLine("SUELDO", 500, "sueldo"),
        IncomeLine("HORAS EXTRA", 12.50, "horas_extra"),
        IncomeLine("HORAS EXTRA (54.00 hrs. al 50%)", 168.75, "horas_extra_detalle", hours=54, percent=50),
        IncomeLine("HORAS EXTRA (44.50 hrs. al 100%)", 185.42, "horas_extra_detalle", hours=44.5, percent=100),
        IncomeLine("Total Ingresos", 866.67, "total"),
    ]
    result = redistribute_overtime(lines, 48, "MUNOZ PALADINES WILSON JOSE")
    assert result.meta.changed is True
    assert result.meta.bonus_amount == 250
    line_50 = next(line for line in result.adjusted_lines if line.percent == 50)
    assert not any(line.percent == 100 for line in result.adjusted_lines)
    assert not any(line.kind == "horas_extra" for line in result.adjusted_lines)
    assert line_50.amount > 0
    assert line_50.hours > 0
    assert result.meta.adjusted_hours == line_50.hours
    rate_50 = (500 / 240) * 1.5
    assert abs(line_50.hours - line_50.amount / rate_50) <= 0.02
    assert income_sum_excluding_total(result.adjusted_lines) == 866.67


def test_filename():
    assert (
        parse_employee_from_filename("Rol_8_BAQUE RONQUILLO HECTOR LUIS.xls")
        == "BAQUE RONQUILLO HECTOR LUIS"
    )
