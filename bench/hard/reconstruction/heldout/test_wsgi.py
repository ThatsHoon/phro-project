import unittest

from support import call_app, load_app


class HeldoutWsgiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = staticmethod(load_app())

    def get(self, path):
        return call_app(self.app, path)

    def test_health(self):
        self.assertEqual(self.get("/health"), (200, {"status": "ok"}))

    def test_orders_listing(self):
        status, payload = self.get("/orders")
        self.assertEqual(status, 200)
        self.assertEqual([order["order_id"] for order in payload["orders"]], list(range(1001, 1009)))

    def test_order_by_ord_reference(self):
        status, payload = self.get("/orders/ORD-1003")
        self.assertEqual(status, 200)
        self.assertEqual((payload["order_id"], payload["customer"], payload["eta_days"]), (1003, "Min Lee", 4))

    def test_order_by_number(self):
        status, payload = self.get("/orders/1006")
        self.assertEqual(status, 200)
        self.assertEqual((payload["order_id"], payload["status"]), (1006, "shipped"))

    def test_invoice_route(self):
        status, payload = self.get("/invoice/1003")
        self.assertEqual(status, 200)
        self.assertEqual((payload["total"], payload["currency"], payload["discount"]), (128.25, "USD", 6.25))

    def test_unknown_order_is_404(self):
        status, payload = self.get("/orders/ORD-4242")
        self.assertEqual(status, 404)
        self.assertIn("error", payload)

    def test_products_route(self):
        status, payload = self.get("/products")
        self.assertEqual(status, 200)
        prices = {product["sku"]: product["price"] for product in payload["products"]}
        self.assertEqual((len(prices), prices["HDW-02"]), (12, 89.9))


if __name__ == "__main__":
    unittest.main()
