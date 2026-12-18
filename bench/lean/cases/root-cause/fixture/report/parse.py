def parse_line(line):
    """'<sku>,<qty>' -> (sku, qty)."""
    if not line.strip():
        return None, None
    sku, qty = line.strip().split(",")
    return sku, int(qty)


def parse(lines):
    return [parse_line(l) for l in lines]
