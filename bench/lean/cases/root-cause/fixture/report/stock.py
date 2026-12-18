from .parse import parse


def low_stock(lines, threshold=5):
    return sorted(sku for sku, qty in parse(lines) if qty < threshold)
