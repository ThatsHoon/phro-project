# HTTP API

All routes are GET and return JSON. The app is the WSGI callable `orderflow.web:app`.

| Route | Returns |
| --- | --- |
| `/health` | `{"status": "ok"}` |
| `/orders` | every order: id, status, customer id, date |
| `/orders/{ref}` | one order with its lines and a delivery estimate; `ref` is `1003` or `ORD-1003` |
| `/invoice/{order_id}` | the invoice of one order, the same numbers as `python -m orderflow invoice` |
| `/products` | every product with price and stock |
| `/inventory/low` | products under the API's low-stock threshold |

Unknown routes and unknown ids answer 404 with `{"error": ...}`. Other methods answer 405.

The partner feed route was removed in 1.3.0.
