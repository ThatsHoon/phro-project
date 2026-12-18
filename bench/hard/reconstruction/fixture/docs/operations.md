# Operations

The service is deployed to `/srv/orderflow` on the shop server.

## Scheduled jobs

`deploy/orderflow.cron` is installed as the crontab of the `orderflow` user:

- 02:15 every night: the nightly sales summary, `scripts/nightly_report.py --date yesterday`, appended to `/var/log/orderflow/nightly.log`.
- every 30 minutes: `python3 -m orderflow low-stock --quiet`; cron mails the output to ops.

## API process

`deploy/orderflow.service` runs `serve.py` under systemd. Restart with `systemctl restart orderflow`.

## Data fixes

Before editing order data by hand, run `python tools/reconcile.py data` and keep its output with the change. To recompute stored totals after a pricing change, run `python scripts/backfill_totals.py > /tmp/order_totals.csv` and compare.
