from dataclasses import dataclass

from orderflow.errors import NotFound
from orderflow.orders import Order, load_orders
from orderflow.storage import read_csv


@dataclass
class Customer:
    customer_id: str
    name: str
    email: str
    region: str
    tier: str


def load_customers():
    return [Customer(**row) for row in read_csv("customers.csv")]


def get_customer(customer_id):
    for customer in load_customers():
        if customer.customer_id == customer_id:
            return customer
    raise NotFound("customer %s not found" % customer_id)


def history(customer_id) -> list[Order]:
    return [order for order in load_orders() if order.customer_id == customer_id]
