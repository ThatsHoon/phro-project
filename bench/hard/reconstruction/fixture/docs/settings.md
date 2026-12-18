# Settings

`orderflow/settings.py` reads the `[orderflow]` section of `orderflow.ini`, then lets an environment variable `ORDERFLOW_<KEY>` override each key.

| Key | Default | Meaning |
| --- | --- | --- |
| currency | USD | currency code printed on invoices and reports |
| tax_region | default | tax region used when a customer has none |
| low_stock_threshold | 5 | stock below this is reported as low |
| data_dir | data | folder with the data files |
