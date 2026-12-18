"""Nightly: copy yesterday's users and invoices to the analytics warehouse.
Partitions are kept for two years."""
from datetime import date, timedelta


def run(db, warehouse):
    day = date.today() - timedelta(days=1)
    warehouse.write("users", day, db.query("SELECT id, email, referred_by_id FROM users"))
    warehouse.write("invoices", day, db.query("SELECT * FROM invoices"))
