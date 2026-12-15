"""Download the Olist dataset and replay it as monthly change batches.

The public dataset is a single final snapshot. A real pipeline sees orders evolve,
so `partition` rebuilds what the source would have exported at each month end:
an order appears in every month in which one of its recorded events happened,
showing only what was known by then. Timestamps are the real ones; intermediate
statuses are derived from them.
"""

import shutil
import urllib.request
import zipfile
from pathlib import Path

import duckdb

DATASET_URL = "https://www.kaggle.com/api/v1/datasets/download/olistbr/brazilian-ecommerce"

SOURCE_FILES = {
    "customers": "olist_customers_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
    "products": "olist_products_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
}

# Selected per month; `batch` is the first day of that month.
MONTHLY_QUERIES = {
    "customers": """
        select customers.customer_id, customer_unique_id, customer_city, customer_state,
               purchased_at as seen_at, date_trunc('month', purchased_at) as batch
        from customers inner join order_times using (customer_id)
    """,
    "orders": """
        with events as (
            select *, unnest([purchased_at, approved_at, shipped_at, delivered_at]) as event_at
            from order_times
        ),
        batches as (
            -- Some source orders have a shipping date before their purchase; without
            -- greatest() they could arrive months ahead of their own customer.
            select distinct * exclude (event_at),
                   date_trunc('month', greatest(event_at, purchased_at)) as batch
            from events where event_at is not null
        ),
        known as (
            select *, batch + interval 1 month as as_of from batches
        )
        select order_id, customer_id,
               case
                   when greatest(purchased_at, approved_at, shipped_at, delivered_at) < as_of
                       then order_status
                   when shipped_at < as_of then 'shipped'
                   when approved_at < as_of then 'approved'
                   else 'created'
               end as status,
               purchased_at,
               case when approved_at < as_of then approved_at end as approved_at,
               case when shipped_at < as_of then shipped_at end as shipped_at,
               case when delivered_at < as_of then delivered_at end as delivered_at,
               estimated_delivery_date,
               batch
        from known
    """,
    "order_items": """
        select order_id, order_item_id as line_number, product_id, price, freight_value,
               date_trunc('month', purchased_at) as batch
        from order_items inner join order_times using (order_id)
    """,
    "payments": """
        select order_id, payment_sequential, payment_type, payment_value,
               date_trunc('month', purchased_at) as batch
        from payments inner join order_times using (order_id)
    """,
    # Free-text comments are left out: no model uses them.
    "reviews": """
        select review_id, order_id, review_score, review_answer_timestamp as answered_at,
               date_trunc('month', greatest(review_creation_date::timestamp, purchased_at)) as batch
        from reviews inner join order_times using (order_id)
    """,
}

REFERENCE_QUERIES = {
    "products": "select product_id, product_category_name as category from products",
    "category_translation": """
        select product_category_name as category, product_category_name_english as category_english
        from category_translation
    """,
}


def download(source_dir: Path) -> bool:
    """Fetch the dataset unless it is already there. Returns True if it was downloaded."""
    if all((source_dir / name).exists() for name in SOURCE_FILES.values()):
        return False
    source_dir.mkdir(parents=True, exist_ok=True)
    archive = source_dir / "olist.zip"
    partial = archive.with_suffix(".part")
    with urllib.request.urlopen(DATASET_URL, timeout=60) as response, partial.open("wb") as target:
        shutil.copyfileobj(response, target)
    partial.replace(archive)
    with zipfile.ZipFile(archive) as bundle:
        for name in SOURCE_FILES.values():
            bundle.extract(name, source_dir)
    return True


def _literal(path: Path) -> str:
    return "'" + path.as_posix().replace("'", "''") + "'"


def partition(source_dir: Path, landing_dir: Path, until: str | None = None) -> int:
    """Write landing files up to month `until` (YYYY-MM, inclusive); return their number."""
    files = 0
    with duckdb.connect() as con:
        for entity, name in SOURCE_FILES.items():
            con.execute(
                f"create table {entity} as select * from "
                f"read_csv({_literal(source_dir / name)}, header = true, all_varchar = true)"
            )
        con.execute(
            """
            create table order_times as
            select order_id, customer_id, order_status,
                   order_purchase_timestamp::timestamp as purchased_at,
                   order_approved_at::timestamp as approved_at,
                   order_delivered_carrier_date::timestamp as shipped_at,
                   order_delivered_customer_date::timestamp as delivered_at,
                   order_estimated_delivery_date::timestamp::date as estimated_delivery_date
            from orders
            """
        )

        def write(entity: str, name: str, sql: str) -> None:
            nonlocal files
            path = landing_dir / entity / f"{name}.csv"
            path.parent.mkdir(parents=True, exist_ok=True)
            # A total order makes the files byte-identical between runs.
            con.execute(f"copy ({sql} order by all) to {_literal(path)} (format csv, header true)")
            files += 1

        for entity, sql in REFERENCE_QUERIES.items():
            write(entity, "all", sql)
        for entity, sql in MONTHLY_QUERIES.items():
            con.execute(f"create table batch_{entity} as {sql}")
            months = con.execute(
                f"select distinct strftime(batch, '%Y-%m') from batch_{entity} order by 1"
            ).fetchall()
            for (month,) in months:
                if until is None or month <= until:
                    write(
                        entity,
                        month,
                        f"select * exclude (batch) from batch_{entity} "
                        f"where strftime(batch, '%Y-%m') = '{month}'",
                    )
    return files
