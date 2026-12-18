import argparse
import sys

from orderflow import customers, inventory, invoice, orders, reports, settings
from orderflow.constants import REVENUE_STATUSES
from orderflow.errors import NotFound, ValidationError
from orderflow.formatting import money, table
from orderflow.notifications import format_low_stock_alert, summary_line
from orderflow.validation import check_status


def cmd_list_orders(args):
    status = check_status(args.status) if args.status else None
    rows = []
    for order in orders.load_orders(status):
        rows.append((order.order_id, order.created, order.status, order.customer_id, order.customer.name))
    print(table(("order", "created", "status", "customer", "name"), rows))
    return 0


def cmd_invoice(args):
    data = invoice.build_invoice(args.order_id)
    currency = data["currency"]
    print("Invoice %d for %s" % (data["order_id"], data["customer"]))
    for line in data["lines"]:
        print("  %-7s x%-3d @ %8.2f = %9.2f" % (line["sku"], line["qty"], line["unit_price"], line["total"]))
    print("Subtotal  %s" % money(data["subtotal"], currency))
    print("Discount  %s (%d%%)" % (money(data["discount"], currency), data["discount_percent"]))
    print("Tax       %s" % money(data["tax"], currency))
    print("Shipping  %s" % money(data["shipping"], currency))
    print("TOTAL     %s" % money(data["total"], currency))
    return 0


def cmd_report(args):
    currency = settings.get("currency")
    by_category = reports.sales_by_category()
    rows = [
        (category, "%.2f" % values["revenue"], values["units"], "%.2f" % values["avg"])
        for category, values in by_category.items()
    ]
    print("Sales report (%s)" % " + ".join(REVENUE_STATUSES))
    print(table(("category", "revenue", "units", "avg"), rows))
    total = reports.round_money(sum(values["revenue"] for values in by_category.values()))
    print("TOTAL %s" % money(total, currency))
    print("Top customers")
    for customer_id, name, amount in reports.top_customers():
        print("  %s %s %s" % (customer_id, name, money(amount, currency)))
    return 0


def cmd_low_stock(args):
    products = inventory.low_stock(args.threshold)
    if args.quiet:
        print(summary_line(products))
    else:
        print(format_low_stock_alert(products))
    return 0


def cmd_customer(args):
    customer = customers.get_customer(args.customer_id)
    placed = customers.history(customer.customer_id)
    counted = [order for order in placed if order.status in REVENUE_STATUSES]
    lifetime = sum(invoice.build_invoice(order.order_id)["total"] for order in counted)
    currency = settings.get("currency")
    print("%s %s (%s, %s)" % (customer.customer_id, customer.name, customer.tier or "-", customer.region or "-"))
    print("orders: %d (%d counted)" % (len(placed), len(counted)))
    print("lifetime: %s" % money(lifetime, currency))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="orderflow", description="Order processing tools")
    commands = parser.add_subparsers(dest="command", required=True)

    listing = commands.add_parser("list-orders", help="list orders")
    listing.add_argument("--status")
    listing.set_defaults(handler=cmd_list_orders)

    bill = commands.add_parser("invoice", help="print the invoice of one order")
    bill.add_argument("order_id", type=int)
    bill.set_defaults(handler=cmd_invoice)

    report = commands.add_parser("report", help="sales report by category")
    report.set_defaults(handler=cmd_report)

    stock = commands.add_parser("low-stock", help="products running out")
    stock.add_argument("--threshold", type=int)
    stock.add_argument("--quiet", action="store_true")
    stock.set_defaults(handler=cmd_low_stock)

    person = commands.add_parser("customer", help="one customer's summary")
    person.add_argument("customer_id")
    person.set_defaults(handler=cmd_customer)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except (NotFound, ValidationError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
