import json
import os
import unittest
from wsgiref.util import setup_testing_defaults

from orderflow.web import app

HERE = os.path.dirname(os.path.abspath(__file__))


def call(path, method="GET"):
    environ = {"PATH_INFO": path, "REQUEST_METHOD": method}
    setup_testing_defaults(environ)
    captured = {}

    def start_response(status, headers):
        captured["status"] = status

    body = b"".join(app(environ, start_response))
    return captured["status"], json.loads(body)


class WebTests(unittest.TestCase):
    def test_health(self):
        self.assertEqual(call("/health"), ("200 OK", {"status": "ok"}))

    def test_orders_listing(self):
        status, payload = call("/orders")
        self.assertEqual(status, "200 OK")
        self.assertEqual(len(payload["orders"]), 8)

    def test_order_by_reference(self):
        with open(os.path.join(HERE, "fixtures", "sample_order.json"), encoding="utf-8") as handle:
            expected = json.load(handle)
        self.assertEqual(call("/orders/ORD-1003"), ("200 OK", expected))

    def test_unknown_route(self):
        status, payload = call("/nope")
        self.assertEqual(status, "404 Not Found")


if __name__ == "__main__":
    unittest.main()
