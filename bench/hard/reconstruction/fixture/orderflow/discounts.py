from orderflow.errors import ValidationError
from orderflow.pricing import round_money
from orderflow.storage import read_json


def load_rules():
    return read_json("discounts.json")


def discount_percent(code, tier=None, total_qty=0):
    rules = load_rules()
    percent = 0
    if code:
        rule = rules["codes"].get(code)
        if rule is None:
            raise ValidationError("unknown discount code: %s" % code)
        if total_qty >= rule.get("min_qty", 0):
            percent = rule["percent"]
    if tier:
        percent = max(percent, rules["tiers"].get(tier, 0))
    return percent


def discount_amount(amount, percent):
    return round_money(amount * percent / 100)
