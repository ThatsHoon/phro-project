# Data model

| File | Columns or keys |
| --- | --- |
| `data/products.csv` | sku, name, category, price, stock, warehouse |
| `data/customers.csv` | customer_id, name, email, region, tier |
| `data/orders.csv` | order_id, customer_id, created, status, discount_code |
| `data/order_lines.csv` | order_id, sku, qty |
| `data/tax_rates.json` | region to rate, with a `default` entry |
| `data/discounts.json` | `codes` (percent, optional min_qty) and `tiers` (percent per loyalty tier) |
| `data/warehouses.json` | warehouse to base delivery days and remote regions |

Order status is one of new, paid, shipped, cancelled. Revenue counts paid and shipped orders.
Prices are in the shop currency with two decimals; a line's unit price is the product's current price.
