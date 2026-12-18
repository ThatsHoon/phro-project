import unittest

from orderflow.discounts import discount_percent
from orderflow.errors import ValidationError


class DiscountTests(unittest.TestCase):
    def test_code_percent(self):
        self.assertEqual(discount_percent("WELCOME10"), 10)

    def test_bulk_code_needs_min_qty(self):
        self.assertEqual(discount_percent("BULK15", None, 5), 0)
        self.assertEqual(discount_percent("BULK15", None, 10), 15)

    def test_tier_applies_without_code(self):
        self.assertEqual(discount_percent("", "gold"), 5)
        self.assertEqual(discount_percent("", "silver"), 2)

    def test_unknown_code_rejected(self):
        with self.assertRaises(ValidationError):
            discount_percent("FREE100")


if __name__ == "__main__":
    unittest.main()
