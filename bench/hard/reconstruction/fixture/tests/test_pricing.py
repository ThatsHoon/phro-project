import unittest

from orderflow.models import OrderLine
from orderflow.pricing import line_total, round_money, subtotal


class PricingTests(unittest.TestCase):
    def test_line_total_multiplies_qty(self):
        self.assertEqual(line_total(2.85, 2), 5.7)

    def test_line_total_single_unit(self):
        self.assertEqual(line_total(24.99, 1), 24.99)

    def test_subtotal_sums_lines(self):
        lines = [OrderLine("CAB-01", 2, 2.5), OrderLine("HDW-02", 1, 89.9)]
        self.assertEqual(subtotal(lines), 94.9)

    def test_round_money_keeps_cents(self):
        self.assertEqual(round_money(9.49), 9.49)

    def test_round_money_drops_long_tail(self):
        self.assertEqual(round_money(14.8425), 14.84)


if __name__ == "__main__":
    unittest.main()
