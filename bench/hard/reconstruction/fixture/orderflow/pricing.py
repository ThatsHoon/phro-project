from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def round_money(value):
    return float(Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP))


def line_total(unit_price, qty):
    return round_money(unit_price * qty)


def subtotal(lines):
    return round_money(sum(line_total(line.unit_price, line.qty) for line in lines))
