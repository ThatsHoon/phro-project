from shop.pricing import discount


def invoice_line(amount, percent_off):
    return f"{discount(amount, percent_off):.2f}"
