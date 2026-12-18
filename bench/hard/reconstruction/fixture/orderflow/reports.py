from decimal import ROUND_HALF_UP, Decimal

from orderflow.constants import REVENUE_STATUSES
from orderflow.customers import load_customers
from orderflow.inventory import product_index
from orderflow.orders import load_orders

CENT = Decimal("0.01")


def round_money(value):
    return float(Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP))


def revenue_orders():
    return [order for order in load_orders() if order.status in REVENUE_STATUSES]


def sales_by_category(orders=None):
    if orders is None:
        orders = revenue_orders()
    products = product_index()
    revenue = {}
    units = {}
    for order in orders:
        for line in order.lines:
            category = products[line.sku].category
            revenue[category] = revenue.get(category, 0.0) + line.unit_price * line.qty
            units[category] = units.get(category, 0) + line.qty
    return {
        category: {
            "revenue": round_money(revenue[category]),
            "units": units[category],
            "avg": round_money(revenue[category] / units[category]),
        }
        for category in sorted(revenue)
    }


def top_customers(limit=3, orders=None):
    if orders is None:
        orders = revenue_orders()
    names = {customer.customer_id: customer.name for customer in load_customers()}
    spent = {}
    for order in orders:
        amount = sum(line.unit_price * line.qty for line in order.lines)
        spent[order.customer_id] = spent.get(order.customer_id, 0.0) + amount
    ranked = sorted(spent.items(), key=lambda item: (-item[1], item[0]))[:limit]
    return [(customer_id, names[customer_id], round_money(amount)) for customer_id, amount in ranked]
