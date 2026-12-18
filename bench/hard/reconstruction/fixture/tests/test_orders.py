import unittest

from orderflow.orders import get_order, load_orders


class OrderTests(unittest.TestCase):
    def test_load_all_orders(self):
        self.assertEqual(len(load_orders()), 8)

    def test_filter_by_status(self):
        self.assertEqual([order.order_id for order in load_orders("paid")], [1001, 1003, 1007])

    def test_order_lines_have_prices(self):
        order = get_order(1006)
        self.assertEqual([(line.sku, line.qty, line.unit_price) for line in order.lines], [("SFT-02", 2, 45.0), ("CAB-02", 2, 2.85)])

    def test_total_qty(self):
        self.assertEqual(get_order(1007).total_qty, 11)

    def test_customer_property(self):
        self.assertEqual(get_order(1002).customer.name, "Min Lee")


if __name__ == "__main__":
    unittest.main()
