# E-commerce data pipeline

An end-to-end batch pipeline that turns about 100,000 real marketplace orders into
a tested dimensional model and a dashboard, using Python, DuckDB and dbt. It runs on
a laptop with no Docker and no cloud account.

![Dashboard](docs/dashboard.png)

**Main finding:** late delivery goes with much lower review scores. Orders delivered
more than a week late average 1.70 out of 5, against 4.32 for those delivered more
than a week early. About 6.8% of delivered orders were late.

```mermaid
flowchart LR
    A[Olist dataset] -->|replay as monthly batches| B[Landing zone]
    B -->|incremental load| C[(raw)]
    C -->|dbt: type, clean, deduplicate| D[(staging)]
    D -->|dbt: facts and dimensions| E[(marts)]
    E --> F[HTML dashboard]
```

## Data

[Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce):
real, anonymised orders from 2016 to 2018, licensed
[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The pipeline
downloads it on first run; the order data is not stored in this repository.

The dataset is one final snapshot. To exercise incremental loading, the extract step
replays it month by month: each batch shows an order only as far as it had progressed
by that month's end. Purchase, approval, shipping and delivery times are the real
ones. The intermediate statuses are derived from them.

## Quick start

Requires Python 3.12 and an internet connection for the first run (45 MB).

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1        # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m pipeline run
```

Then open `docs/index.html`.

| Command | What it does |
|---|---|
| `python -m pipeline run` | Every step, in order |
| `python -m pipeline run --until 2018-06` | Release batches only up to that month |
| `python -m pipeline extract` | Download the data and write the batches |
| `python -m pipeline load` | Load new or changed files into `raw` |
| `python -m pipeline transform` | Build and test the dbt models |
| `python -m pipeline transform --full-refresh` | Rebuild incremental models from scratch |
| `python -m pipeline report` | Print headline metrics |
| `python -m pipeline dashboard` | Write `docs/index.html` |
| `pytest` | Run the tests, offline, on a small fixture |

To watch the incremental path, start without a `data/olist/warehouse.duckdb`, run with
`--until 2018-06`, then run again without it: only the later months are loaded.

## Data model

| Model | Grain | Notes |
|---|---|---|
| `dim_customers` | customer location | SCD type 2, tracks moves between cities |
| `dim_products` | product | English category names |
| `dim_date` | day | Covers the order date range |
| `fct_orders` | order | Incremental, linked to the customer version at order time |
| `fct_order_items` | order line | Price and freight as charged |
| `mart_daily_sales` | day | Orders, sales, cancellations |
| `mart_delivery_experience` | delivery bucket | Review score against delivery delay |
| `mart_customer_rfm` | customer | Recency, frequency, monetary value |
| `mart_cohort_retention` | cohort x month | Repeat purchase rate |

## Design decisions

- **Idempotent loads.** Each file's hash is logged. Unchanged files are skipped and
  changed files replace their own rows, inside one transaction per file.
- **Text in raw, types in staging.** A malformed value fails a dbt model visibly
  and does not block ingestion.
- **Late-arriving updates.** `fct_orders` selects by load time, not order date, so a
  delivery or review that lands months later updates the existing order.
- **Incremental equals full.** An integration test builds in two batches and checks
  that the result matches a full refresh.
- **Reconciliation.** A dbt test fails if sales differ between staging, the facts
  and the daily mart.

## What the real data needed

- Olist's `customer_id` is new for every order; `customer_unique_id` is the person.
  Counting the first one would hide every repeat customer.
- One order has a shipping date six months before its purchase. A dbt `not_null` test
  caught it arriving before its own customer, and the extract now guards against it.
- Payments differ from items plus freight on about 0.3% of delivered orders. The test
  allows up to 0.5%, so a join error would still fail it.
- About 97% of customers bought once, so `mart_customer_rfm` has no quintile scores:
  they would rank identical customers at random.

## Known limitations

- If a corrected source file removes an order altogether, run `transform
  --full-refresh`: the incremental model updates rows but does not delete them.
- DuckDB allows one writing process at a time, so this design suits a single
  scheduled job, not concurrent writers.
- The review finding is an association. It does not prove that delay alone lowers
  the score.
