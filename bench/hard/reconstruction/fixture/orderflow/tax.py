import json

from orderflow import settings


def load_rates():
    with open("data/tax_rates.json", encoding="utf-8") as handle:
        return json.load(handle)


def rate_for(region):
    rates = load_rates()
    if region and region in rates:
        return rates[region]
    return rates[settings.get("tax_region")]
