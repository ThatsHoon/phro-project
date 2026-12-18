import unittest

from orderflow.tax import rate_for


class TaxTests(unittest.TestCase):
    def test_known_region_rate(self):
        self.assertEqual(rate_for("NY"), 0.08)

    def test_unknown_region_falls_back(self):
        self.assertEqual(rate_for("ZZ"), 0.1)

    def test_empty_region_falls_back(self):
        self.assertEqual(rate_for(""), 0.1)


if __name__ == "__main__":
    unittest.main()
