from dataclasses import dataclass, field

from orderflow import customers
from orderflow.errors import NotFound
from orderflow.inventory import product_index
from orderflow.models import OrderLine
from orderflow.storage import read_csv


@dataclass
class Order:
    order_id: int
    customer_id: str
    created: str
    status: str
    discount_code: str
    lines: list = field(default_factory=list)

    @property
    def customer(self):
        return customers.get_customer(self.customer_id)

    @property
    def total_qty(self):
        return sum(line.qty for line in self.lines)


def _lines_by_order():
    products = product_index()
    lines = {}
    for row in read_csv("order_lines.csv"):
        product = products[row["sku"]]
        line = OrderLine(sku=row["sku"], qty=int(row["qty"]), unit_price=product.price)
        lines.setdefault(int(row["order_id"]), []).append(line)
    return lines


def load_orders(status=None):
    lines = _lines_by_order()
    result = []
    for row in read_csv("orders.csv"):
        order_id = int(row["order_id"])
        order = Order(
            order_id=order_id,
            customer_id=row["customer_id"],
            created=row["created"],
            status=row["status"],
            discount_code=row["discount_code"],
            lines=lines.get(order_id, []),
        )
        if status is None or order.status == status:
            result.append(order)
    return result


def get_order(order_id):
    for order in load_orders():
        if order.order_id == order_id:
            return order
    raise NotFound("order %s not found" % order_id)
