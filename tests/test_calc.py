from decimal import Decimal

from estimator.calc import (
    apply_markup,
    eval_formula,
    labor_cost,
    material_cost,
    order_qty,
    with_vat,
)


def test_sample_lines_match_hand_totals():
    line_1_order = order_qty("1000", "15", "0")
    line_1_mat = material_cost(line_1_order, "12", "0")
    line_1_labor, line_1_hours = labor_cost("1000", "manhour", "0.04", "1", "250")
    assert line_1_order == Decimal("1150")
    assert line_1_mat == Decimal("13800.00")
    assert line_1_hours == Decimal("40")
    assert line_1_labor == Decimal("10000.00")

    line_2_order = order_qty("80", "5", "0")
    line_2_mat = material_cost(line_2_order, "850", "5")
    line_2_labor, _hours = labor_cost("80", "per_unit", "150", "1.1", "250")
    assert line_2_order == Decimal("84")
    assert line_2_mat == Decimal("67830.00")
    assert line_2_labor == Decimal("13200.00")

    line_3_order = order_qty("40", "10", "2")
    line_3_mat = material_cost(line_3_order, "450", "0")
    line_3_labor, line_3_hours = labor_cost("40", "manhour", "0.5", "1.2", "250")
    assert line_3_order == Decimal("46")
    assert line_3_mat == Decimal("20700.00")
    assert line_3_hours == Decimal("24")
    assert line_3_labor == Decimal("6000.00")

    line_4_order = order_qty("20", "5", "0")
    line_4_mat = material_cost(line_4_order, "700", "0")
    line_4_labor, _hours = labor_cost("20", "per_unit", "200", "1", "250")
    assert line_4_order == Decimal("21")
    assert line_4_mat == Decimal("14700.00")
    assert line_4_labor == Decimal("4000.00")

    material = line_1_mat + line_2_mat + line_3_mat + line_4_mat
    labor = line_1_labor + line_2_labor + line_3_labor + line_4_labor
    assert material == Decimal("117030.00")
    assert labor == Decimal("33200.00")
    cost = material + labor + Decimal("15000.00") + Decimal("25000.00")
    assert cost == Decimal("190230.00")
    after = apply_markup(cost, "10", "0", "5", "10", 0)
    assert after == Decimal("237787.50")
    before, vat, grand = with_vat(after + Decimal("10000.00"), "7")
    assert before == Decimal("247787.50")
    assert vat == Decimal("17345.13")
    assert grand == Decimal("265132.63")
    factor_pure = (material + labor) * Decimal("1.30")
    factor_before, factor_vat, factor_grand = with_vat(factor_pure + Decimal("10000"), "7")
    assert factor_pure == Decimal("195299.00")
    assert factor_before == Decimal("205299.00")
    assert factor_vat == Decimal("14370.93")
    assert factor_grand == Decimal("219669.93")


def test_compound_markup_multiplies_each_percent():
    assert apply_markup("1000", "10", "0", "0", "10", 0) == Decimal("1200.00")
    assert apply_markup("1000", "10", "0", "0", "10", 1) == Decimal("1210.00")


def test_formula_accepts_only_arithmetic():
    assert eval_formula("12*8+4") == Decimal("100")
    try:
        eval_formula("__import__('os')")
        raised = False
    except ValueError:
        raised = True
    assert raised
