from shop.pricing import discount, tax


class Cart:
    def __init__(self, items, percent_off=0):
        self.items = items
        self.percent_off = percent_off

    def subtotal(self):
        return sum(price * qty for price, qty in self.items)

    def total(self):
        net = discount(self.subtotal(), self.percent_off)
        return net + tax(net)
