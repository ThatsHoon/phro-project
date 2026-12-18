import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from orderflow.invoice import build_invoice  # noqa: E402
from orderflow.orders import load_orders  # noqa: E402


def main():
    writer = csv.writer(sys.stdout)
    writer.writerow(["order_id", "status", "subtotal", "discount", "tax", "shipping", "total"])
    for order in load_orders():
        data = build_invoice(order.order_id)
        writer.writerow([order.order_id, order.status, data["subtotal"], data["discount"], data["tax"], data["shipping"], data["total"]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
