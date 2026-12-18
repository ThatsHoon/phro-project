# orderflow

Order processing for the shop: orders, invoices, stock alerts and sales reports.
Python 3.10 or newer, standard library only.

## Layout

- `orderflow/`: the package (CLI in `orderflow/cli.py`, HTTP API in `orderflow/web.py`)
- `data/`: the CSV and JSON files the service reads: `data/products.csv`, `data/customers.csv`, `data/orders.csv`, `data/order_lines.csv`, `data/tax_rates.json`, `data/discounts.json`, `data/warehouses.json`
- `orderflow.ini`: service settings
- `deploy/`: cron and systemd files
- `docs/`: architecture, API, operations
- `tests/`: unit tests

## Command line

Run from the repository root; the service reads `orderflow.ini` and `data/` from the working directory.

    python -m orderflow list-orders [--status paid]
    python -m orderflow invoice 1003
    python -m orderflow report
    python -m orderflow low-stock [--threshold N] [--quiet]
    python -m orderflow customer C002

## HTTP API

The WSGI callable is `orderflow.web:app`; mount it in any WSGI server. For local use, `python serve.py` serves it on port 8080. Routes are listed in `docs/api.md`.

## Nightly job

Cron (`deploy/orderflow.cron`) runs the nightly sales summary every night at 02:15:

    python tools/nightly_report.py --date yesterday

## Reconciliation

    python tools/reconcile.py data

checks order lines against orders and products. See `docs/operations.md`.

## Tests

    python -m unittest discover -s tests -t .
