from .http import get_json

RATES_URL = "https://rates.example.test/latest"


def fetch_rates():
    return get_json(RATES_URL)["rates"]
