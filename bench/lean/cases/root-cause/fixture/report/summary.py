from .parse import parse


def totals(lines):
    out = {}
    for sku, qty in parse(lines):
        out[sku] = out.get(sku, 0)
        out[sku] += qty
    return out
