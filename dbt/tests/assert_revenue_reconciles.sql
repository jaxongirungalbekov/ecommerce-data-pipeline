-- Revenue must agree between staging, both facts and the daily mart. Comparing with
-- staging also catches an incremental fact that has drifted from its source.
with totals as (
    select
        (
            select sum(items.line_amount)
            from {{ ref('stg_order_items') }} as items
            inner join {{ ref('stg_orders') }} as orders on items.order_id = orders.order_id
            where orders.status = 'delivered'
        ) as staging_revenue,
        (select sum(revenue) from {{ ref('fct_orders') }}) as orders_revenue,
        (select sum(revenue) from {{ ref('fct_order_items') }}) as items_revenue,
        (select sum(revenue) from {{ ref('mart_daily_sales') }}) as daily_revenue
)

select *
from totals
where staging_revenue is distinct from orders_revenue
   or staging_revenue is distinct from items_revenue
   or staging_revenue is distinct from daily_revenue
