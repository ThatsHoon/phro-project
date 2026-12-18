import unittest

from orderflow.errors import NotFound
from orderflow.invoice import build_invoice


class InvoiceTests(unittest.TestCase):
    def test_invoice_total(self):
        self.assertEqual(build_invoice(1003)["total"], 128.25)

    def test_invoice_lines(self):
        self.assertEqual([line["sku"] for line in build_invoice(1003)["lines"]], ["HDW-03", "ACC-01", "SFT-01"])

    def test_invoice_free_shipping_from_100(self):
        self.assertEqual(build_invoice(1003)["shipping"], 0.0)
        self.assertEqual(build_invoice(1006)["shipping"], 7.5)

    def test_invoice_bulk_discount(self):
        data = build_invoice(1007)
        self.assertEqual((data["discount_percent"], data["discount"], data["total"]), (15, 14.84, 97.71))

    def test_invoice_unknown_order(self):
        with self.assertRaises(NotFound):
            build_invoice(9999)


if __name__ == "__main__":
    unittest.main()
