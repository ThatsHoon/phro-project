from orderflow import settings
from orderflow.customers import get_customer
from orderflow.discounts import discount_amount, discount_percent
from orderflow.orders import get_order
from orderflow.pricing import line_total, subtotal
from orderflow.shipping import shipping_cost
from orderflow.tax import rate_for


def round_money(value):
    return round(value, 2)


def build_invoice(order_id):
    order = get_order(order_id)
    customer = get_customer(order.customer_id)
    lines = [
        {
            "sku": line.sku,
            "qty": line.qty,
            "unit_price": line.unit_price,
            "total": line_total(line.unit_price, line.qty),
        }
        for line in order.lines
    ]
    sub = subtotal(order.lines)
    percent = discount_percent(order.discount_code, customer.tier, order.total_qty)
    discount = discount_amount(sub, percent)
    taxable = round_money(sub - discount)
    tax = round_money(taxable * rate_for(customer.region))
    shipping = shipping_cost(sub)
    total = round_money(taxable + tax + shipping)
    return {
        "order_id": order.order_id,
        "customer": customer.name,
        "currency": settings.get("currency"),
        "lines": lines,
        "subtotal": sub,
        "discount_percent": percent,
        "discount": discount,
        "tax": tax,
        "shipping": shipping,
        "total": total,
    }
