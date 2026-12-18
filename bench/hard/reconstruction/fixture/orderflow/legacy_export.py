import csv

from orderflow.orders_v2_backup import load_orders
from orderflow.storage import read_csv


def export_legacy_csv(path):
    names = {row["customer_id"]: row["name"] for row in read_csv("customers.csv")}
    with open(path, "w", newline="", encoding="cp949") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["ORDERNO", "CUSTNAME", "DATE", "STATE", "AMOUNT"])
        for order in load_orders():
            amount = sum(line.unit_price * line.qty for line in order.lines)
            writer.writerow([order.order_id, names.get(order.customer_id, ""), order.created.replace("-", ""), order.status.upper(), "%.2f" % amount])
    return path
