def discount(total, percent):
    """Total after a percentage discount."""
    return total - total * percent


def tax(amount, rate=0.1):
    return round(amount * rate, 2)
