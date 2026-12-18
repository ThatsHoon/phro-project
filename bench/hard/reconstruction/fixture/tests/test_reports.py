import unittest

from orderflow import reports


class ReportTests(unittest.TestCase):
    def test_categories_sorted(self):
        self.assertEqual(list(reports.sales_by_category()), ["accessories", "cables", "hardware", "software"])

    def test_hardware_revenue(self):
        self.assertEqual(reports.sales_by_category()["hardware"], {"revenue": 173.89, "units": 3, "avg": 57.96})

    def test_top_customer(self):
        self.assertEqual(reports.top_customers(1), [("C002", "Min Lee", 219.9)])


if __name__ == "__main__":
    unittest.main()
