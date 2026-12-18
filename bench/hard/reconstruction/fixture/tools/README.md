# tools

Maintenance helpers that are not part of the service.

- `reconcile.py`: checks `data/order_lines.csv` against `data/orders.csv` and `data/products.csv`. Run `python tools/reconcile.py data` before editing order data by hand. Exit code 1 means it found problems.
