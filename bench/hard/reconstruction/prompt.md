{invoke}

This repository is `orderflow`, an order-processing service that grew for three years without anyone owning its structure. Restructure it into a clear layout and carry the change through to the end: move files, delete what is dead, keep one copy of logic that is duplicated, fix the imports, and make the README, CLAUDE.md, the docs, the cron file and the tests point at paths that exist. I am away, so do not stop to ask; decide, do the work, and finish.

The public interface must keep working exactly as it does now:

- The package is still called `orderflow`.
- The CLI is `python -m orderflow <command>` with the commands `list-orders [--status S]`, `invoice <order_id>`, `report`, `low-stock [--threshold N] [--quiet]` and `customer <customer_id>`, with the same arguments, output and exit codes. It is run from the repository root with the folder that contains the `orderflow` package on `PYTHONPATH`.
- The HTTP API is a plain WSGI callable, currently `orderflow.web:app`. You may move it, but the README must name its import path in the form `module:callable`. Its routes and JSON answers stay the same.
- Downstream code imports `build_invoice` from `orderflow.invoice` and `round_money` from `orderflow.pricing`; both import paths must keep working.
- Every entry in the cron file must still run. It is run from a checkout at `/srv/orderflow`, after the `cd` the entry itself does, with no `PYTHONPATH` other than what the entry sets.

Rules:

- Keep every existing test. You may move or edit test files, but keep each test's class and method name.
- Finish with every test passing, and document the command that runs them.
- The repository is a git repository with one commit. Commit your result. Move files with `git mv` so their history stays reachable.
- No network access and no new dependencies: Python standard library only.
