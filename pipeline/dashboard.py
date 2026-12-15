"""Render the marts as one self-contained HTML page (no server, no external assets)."""

import json
from pathlib import Path

import duckdb

TEMPLATE = Path(__file__).with_name("dashboard_template.html")

QUERIES = {
    "kpis": """
        select
            min(order_date) filter (where status = 'delivered')::varchar as first_day,
            max(order_date) filter (where status = 'delivered')::varchar as last_day,
            coalesce(sum(sales_amount), 0)::double as sales,
            count(*) filter (where status = 'delivered') as delivered_orders,
            avg(is_late::integer) filter (where status = 'delivered') as late_rate,
            avg(review_score) filter (where status = 'delivered') as average_review,
            (select avg(is_repeat::integer) from marts.mart_customer_rfm) as repeat_rate
        from marts.fct_orders
    """,
    # 2016 holds a few hundred scattered orders, so the daily series starts in 2017.
    # It ends with the last order that was delivered.
    "daily": """
        select
            order_date::varchar as day,
            sales_amount::double as sales,
            case when count(*) over week = 7 then avg(sales_amount::double) over week end
                as average
        from marts.mart_daily_sales
        where order_date between date '2017-01-01' and (
            select max(order_date) from marts.fct_orders where status = 'delivered'
        )
        window week as (order by order_date rows between 6 preceding and current row)
        order by order_date
    """,
    "categories": """
        select products.category as label, sum(items.sales_amount)::double as value
        from marts.fct_order_items as items
        inner join marts.dim_products as products on items.product_id = products.product_id
        group by 1 order by 2 desc, 1
    """,
    # customer_key points at the customer version valid when the order was placed.
    "states": """
        select
            customers.state_name as label,
            sum(orders.sales_amount)::double as value,
            count(*) filter (where orders.status = 'delivered') as orders,
            avg(orders.is_late::integer) filter (where orders.status = 'delivered') as late_rate
        from marts.fct_orders as orders
        inner join marts.dim_customers as customers
            on orders.customer_key = customers.customer_key
        group by 1 order by 2 desc, 1
    """,
    "delivery": """
        select delivery_bucket as label, average_review as value, orders
        from marts.mart_delivery_experience
        order by bucket_order
    """,
}


def collect(db_path: Path) -> dict:
    data = {}
    with duckdb.connect(str(db_path), read_only=True) as con:
        for name, sql in QUERIES.items():
            cursor = con.execute(sql)
            columns = [column[0] for column in cursor.description]
            data[name] = [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
    data["kpis"] = data["kpis"][0]
    return data


def render(data: dict) -> str:
    # Escaping "<" stops a value such as "</script>" from ending the data block.
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", payload)


def build_dashboard(db_path: Path, output: Path) -> None:
    html = render(collect(db_path))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8", newline="\n")
