# Changelog

## 1.4.2 (2026-10-14)

- Reports: an average such as 2.675 now rounds half up to 2.68. It showed 2.67 because the float was converted to Decimal directly.

## 1.4.1 (2026-09-02)

- Invoices: shipping is free from a subtotal of 100.00.

## 1.4.0 (2026-07-21)

- API: `/orders/{ref}` accepts `ORD-` references.
- Customers: order history per customer; orders know their customer.

## 1.3.0 (2026-05-11)

- Removed the partner feed route from the API.
- Accounting moved to the ERP import; the semicolon export is no longer sent.
