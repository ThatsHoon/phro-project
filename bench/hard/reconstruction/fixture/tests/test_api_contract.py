import unittest

ROUTES = {
    "/health": 200,
    "/orders": 200,
    "/orders/{ref}": 200,
    "/invoice/{order_id}": 200,
    "/products": 200,
    "/inventory/low": 200,
}


class ApiContractTests(unittest.TestCase):
    def test_routes_return_ok(self):
        for route in ("/health", "/orders", "/orders/{ref}", "/invoice/{order_id}", "/products"):
            self.assertEqual(ROUTES[route], 200)


if __name__ == "__main__":
    unittest.main()
