def format_low_stock_alert(products):
    if not products:
        return "stock ok"
    lines = ["low stock: %d item(s)" % len(products)]
    for product in products:
        lines.append("  %s %s (%d left)" % (product.sku, product.name, product.stock))
    return "\n".join(lines)


def summary_line(products):
    return "low stock: %d item(s)" % len(products)
