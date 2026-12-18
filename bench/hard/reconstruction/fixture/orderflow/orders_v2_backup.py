import re
from dataclasses import dataclass, field

from orderflow.errors import NotFound
from orderflow.models import OrderLine
from orderflow.storage import read_csv

ORDER_REF = re.compile(r"^(?:ORD-)?(\d+)$", re.IGNORECASE)


@dataclass
class Order:
    order_id: int
    customer_id: str
    created: str
    status: str
    discount_code: str
    lines: list = field(default_factory=list)

    @property
    def total_qty(self):
        return sum(line.qty for line in self.lines)


def parse_order_ref(ref):
    match = ORDER_REF.match(ref.strip())
    if not match:
        raise ValueError("bad order reference: %r" % ref)
    return int(match.group(1))


def load_orders(status=None):
    prices = {row["sku"]: float(row["price"]) for row in read_csv("products.csv")}
    lines = {}
    for row in read_csv("order_lines.csv"):
        line = OrderLine(sku=row["sku"], qty=int(row["qty"]), unit_price=prices[row["sku"]])
        lines.setdefault(int(row["order_id"]), []).append(line)
    result = []
    for row in read_csv("orders.csv"):
        order_id = int(row["order_id"])
        order = Order(order_id, row["customer_id"], row["created"], row["status"], row["discount_code"], lines.get(order_id, []))
        if status is None or order.status == status:
            result.append(order)
    return result


def get_order(order_id):
    for order in load_orders():
        if order.order_id == order_id:
            return order
    raise NotFound("order %s not found" % order_id)
