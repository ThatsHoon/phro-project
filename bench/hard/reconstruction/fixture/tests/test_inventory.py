import unittest

from orderflow.inventory import get_product, low_stock


class InventoryTests(unittest.TestCase):
    def test_low_stock_default_threshold(self):
        self.assertEqual([product.sku for product in low_stock()], ["CAB-03", "ACC-02", "HDW-02", "CAB-01"])

    def test_low_stock_custom_threshold(self):
        self.assertEqual([product.sku for product in low_stock(3)], ["CAB-03", "ACC-02"])

    def test_get_product_price(self):
        self.assertEqual(get_product("HDW-02").price, 89.9)


if __name__ == "__main__":
    unittest.main()
