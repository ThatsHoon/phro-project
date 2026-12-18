from orderflow.constants import FLAT_SHIPPING, FREE_SHIPPING_FROM
from orderflow.storage import read_json


def shipping_cost(amount):
    if amount >= FREE_SHIPPING_FROM:
        return 0.0
    return FLAT_SHIPPING


def delivery_days(warehouse, region):
    warehouses = read_json("warehouses.json")
    info = warehouses[warehouse]
    days = info["base_days"]
    if region in info["remote_regions"]:
        days += 2
    return days
