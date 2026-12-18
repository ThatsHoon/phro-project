# Architecture

orderflow is a single Python package with two front ends, a CLI and a WSGI app, over the same modules. There is no database: the data is the CSV and JSON files in `data/`.

## Modules

| Module | Role |
| --- | --- |
| `orderflow/cli.py` | argparse front end, one function per command |
| `orderflow/web.py` | WSGI app, JSON over GET routes |
| `orderflow/orders.py` | order loading, `Order` |
| `orderflow/customers.py` | customer loading, order history per customer |
| `orderflow/inventory.py` | products and stock |
| `orderflow/pricing.py` | line totals and subtotals |
| `orderflow/discounts.py` | discount codes and loyalty tiers |
| `orderflow/tax.py` | tax rate per region |
| `orderflow/shipping.py` | shipping cost and delivery estimate |
| `orderflow/invoice.py` | builds an invoice from the pieces above |
| `orderflow/reports.py` | sales by category, top customers |
| `orderflow/storage.py` | reads files from the data folder |
| `orderflow/settings.py` | settings from `orderflow.ini` and the environment |
| `orderflow/legacy_export.py` | semicolon CSV export for the old accounting system |
| `orderflow/xml_feed.py` | product feed for partner shops |
| `orderflow/orders_v2_backup.py` | the order loader as it was before customers were linked to orders |

## Flow of an invoice

`invoice.build_invoice` loads the order (`orders.get_order`), the customer, computes line totals and the subtotal (`pricing`), the discount (`discounts`), the tax (`tax`) and shipping (`shipping`), and returns a dict that both the CLI and the API render.
