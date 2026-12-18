import json
import os

from orderflow import customers, invoice, orders
from orderflow.errors import NotFound
from orderflow.inventory import load_products, low_stock, product_index
from orderflow.orders_v2_backup import parse_order_ref
from orderflow.shipping import delivery_days

CURRENCY = os.environ.get("ORDERFLOW_CURRENCY", "USD")
LOW_STOCK_THRESHOLD = int(os.environ.get("ORDERFLOW_LOW_STOCK_THRESHOLD", "3"))


def _respond(start_response, status, payload):
    body = json.dumps(payload, sort_keys=True).encode("utf-8")
    start_response(status, [("Content-Type", "application/json"), ("Content-Length", str(len(body)))])
    return [body]


def _order_payload(order):
    customer = customers.get_customer(order.customer_id)
    products = product_index()
    eta = max((delivery_days(products[line.sku].warehouse, customer.region) for line in order.lines), default=0)
    return {
        "order_id": order.order_id,
        "status": order.status,
        "created": order.created,
        "customer": customer.name,
        "lines": [{"sku": line.sku, "qty": line.qty} for line in order.lines],
        "eta_days": eta,
    }


def app(environ, start_response):
    method = environ.get("REQUEST_METHOD", "GET")
    path = environ.get("PATH_INFO", "/")
    if method != "GET":
        return _respond(start_response, "405 Method Not Allowed", {"error": "method not allowed"})
    parts = [part for part in path.split("/") if part]
    try:
        if parts == ["health"]:
            return _respond(start_response, "200 OK", {"status": "ok"})
        if parts == ["orders"]:
            listing = [
                {"order_id": order.order_id, "status": order.status, "customer_id": order.customer_id, "created": order.created}
                for order in orders.load_orders()
            ]
            return _respond(start_response, "200 OK", {"orders": listing})
        if len(parts) == 2 and parts[0] == "orders":
            order = orders.get_order(parse_order_ref(parts[1]))
            return _respond(start_response, "200 OK", _order_payload(order))
        if len(parts) == 2 and parts[0] == "invoice":
            data = invoice.build_invoice(int(parts[1]))
            data["currency"] = CURRENCY
            return _respond(start_response, "200 OK", data)
        if parts == ["products"]:
            listing = [
                {"sku": product.sku, "name": product.name, "price": product.price, "stock": product.stock}
                for product in load_products()
            ]
            return _respond(start_response, "200 OK", {"products": listing})
        if parts == ["inventory", "low"]:
            listing = [{"sku": product.sku, "stock": product.stock} for product in low_stock(LOW_STOCK_THRESHOLD)]
            return _respond(start_response, "200 OK", {"threshold": LOW_STOCK_THRESHOLD, "products": listing})
    except (NotFound, ValueError) as exc:
        return _respond(start_response, "404 Not Found", {"error": str(exc)})
    return _respond(start_response, "404 Not Found", {"error": "no route for %s" % path})
