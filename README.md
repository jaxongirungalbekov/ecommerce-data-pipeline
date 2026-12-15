# E-commerce data pipeline

An end-to-end batch pipeline that turns daily e-commerce exports into a tested
dimensional model, using Python, DuckDB and dbt. It runs on a laptop with no
Docker and no cloud account.

```mermaid
flowchart LR
    A[Source simulator] -->|daily CSV files| B[Landing zone]
    B -->|incremental load| C[(raw)]
    C -->|dbt: type, clean, deduplicate| D[(staging)]
    D -->|dbt: facts and dimensions| E[(marts)]
    E --> F[Report / BI]
```

The data is synthetic. The simulator covers a fictional shop in Uzbekistan and
deliberately produces duplicate rows, untidy emails, missing cities and status
changes that arrive days after the order.

## Quick start

Requires Python 3.12.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1        # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m pipeline run
```

| Command | What it does |
|---|---|
| `python -m pipeline run --days 180` | Every step, in order |
| `python -m pipeline generate --days 200` | Write source files |
| `python -m pipeline load` | Load new or changed files into `raw` |
| `python -m pipeline transform` | Build and test the dbt models |
| `python -m pipeline transform --full-refresh` | Rebuild incremental models from scratch |
| `python -m pipeline report` | Print revenue and customer segments |
| `pytest` | Run the Python and integration tests |

To see the incremental path, run with `--days 180` and then `--days 181`: only the
new day's files are loaded.

## Data model

| Model | Grain | Notes |
|---|---|---|
| `dim_customers` | customer version | SCD type 2, tracks moves between cities |
| `dim_products` | product | SCD type 1, current price |
| `dim_date` | day | Covers the order date range |
| `fct_orders` | order | Incremental, linked to the customer version at order time |
| `fct_order_items` | order line | Price as charged |
| `mart_daily_sales` | day | Orders, revenue, cancellations, returns |
| `mart_customer_rfm` | customer | Recency, frequency and monetary segments |
| `mart_cohort_retention` | cohort x month | Repeat purchase rate |

## Design decisions

- **Idempotent loads.** Each file's hash is logged. Unchanged files are skipped and
  changed files replace their own rows, inside one transaction per file.
- **Text in raw, types in staging.** A malformed value fails a dbt model visibly
  and does not block ingestion.
- **Late-arriving updates.** `fct_orders` selects by load time, not order date, so a
  status change that lands days later updates the existing order.
- **Incremental equals full.** An integration test builds in two batches and checks
  that the result matches a full refresh.
- **Reconciliation.** A dbt test fails if revenue differs between staging, the facts
  and the daily mart.

## Known limitations

- If a corrected source file removes an order altogether, run `transform
  --full-refresh`: the incremental model updates rows but does not delete them.
- DuckDB allows one writing process at a time, so this design suits a single
  scheduled job, not concurrent writers.
