import configparser
import os

DEFAULTS = {
    "currency": "USD",
    "tax_region": "default",
    "low_stock_threshold": "5",
    "data_dir": "data",
}

_cache = None


def _load():
    parser = configparser.ConfigParser()
    parser.read("orderflow.ini")
    values = dict(DEFAULTS)
    if parser.has_section("orderflow"):
        values.update(parser["orderflow"])
    for key in list(values):
        override = os.environ.get("ORDERFLOW_" + key.upper())
        if override is not None:
            values[key] = override
    return values


def get(key):
    global _cache
    if _cache is None:
        _cache = _load()
    return _cache[key]


def get_int(key):
    return int(get(key))


def reset():
    global _cache
    _cache = None
