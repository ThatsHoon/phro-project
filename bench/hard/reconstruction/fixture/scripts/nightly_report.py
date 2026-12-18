import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from orderflow import customers, orders, reports  # noqa: E402
from orderflow.constants import REVENUE_STATUSES  # noqa: E402
from orderflow.inventory import low_stock  # noqa: E402


def load_config():
    with open("config/defaults.json", encoding="utf-8") as handle:
        return json.load(handle)


def resolve_day(value):
    if value == "all":
        return None
    if value == "yesterday":
        return (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    return datetime.date.fromisoformat(value).isoformat()


def main(argv=None):
    parser = argparse.ArgumentParser(description="nightly sales summary")
    parser.add_argument("--date", default="all", help="YYYY-MM-DD, yesterday or all")
    args = parser.parse_args(argv)
    config = load_config()
    day = resolve_day(args.date)
    selected = [
        order
        for order in orders.load_orders()
        if order.status in REVENUE_STATUSES and (day is None or order.created == day)
    ]
    by_category = reports.sales_by_category(selected)
    revenue = reports.round_money(sum(values["revenue"] for values in by_category.values()))
    print("%s for %s" % (config["report_title"], day or "all dates"))
    print("orders: %d" % len(selected))
    print("revenue: %s %.2f" % (config["currency"], revenue))
    print("low stock: %d" % len(low_stock(config["low_stock_threshold"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
