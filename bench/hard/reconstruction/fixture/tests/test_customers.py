import unittest

from orderflow import customers
from orderflow.errors import NotFound


class CustomerTests(unittest.TestCase):
    def test_get_customer(self):
        customer = customers.get_customer("C002")
        self.assertEqual((customer.name, customer.region, customer.tier), ("Min Lee", "NY", "gold"))

    def test_unknown_customer_raises(self):
        with self.assertRaises(NotFound):
            customers.get_customer("C999")

    def test_history_lists_orders(self):
        self.assertEqual([order.order_id for order in customers.history("C002")], [1002, 1003])

    def test_load_customers_count(self):
        self.assertEqual(len(customers.load_customers()), 5)


if __name__ == "__main__":
    unittest.main()
