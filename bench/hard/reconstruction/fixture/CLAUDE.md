# orderflow: notes for agents

- Package code is in `orderflow/`. Entry points: `orderflow/__main__.py` (CLI, `python -m orderflow`), `orderflow/web.py` (WSGI), `scripts/nightly_report.py` (cron).
- Money shown to a customer goes through `round_money`.
- Settings: `orderflow/settings.py` reads `orderflow.ini`, then `ORDERFLOW_*` environment variables. The nightly job reads `config/defaults.json`.
- Data lives in `data/`. Do not edit `data/orders.csv` or `data/order_lines.csv` by hand without running `tools/reconcile.py` first.
- Run the tests with `python -m unittest discover -s tests -t .` from the repository root. They need the root as working directory.
- Commit messages: imperative, one line.
