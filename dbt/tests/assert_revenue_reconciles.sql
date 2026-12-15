-- Sales must agree between staging, both facts and the daily mart. Comparing with
-- staging also catches an incremental fact that has drifted from its source.
with totals as (
    select
        (
            select sum(items.price)
            from {{ ref('stg_order_items') }} as items
            inner join {{ ref('stg_orders') }} as orders on items.order_id = orders.order_id
            where orders.status = 'delivered'
        ) as staging_sales,
        (select sum(sales_amount) from {{ ref('fct_orders') }}) as orders_sales,
        (select sum(sales_amount) from {{ ref('fct_order_items') }}) as items_sales,
        (select sum(sales_amount) from {{ ref('mart_daily_sales') }}) as daily_sales
)

select *
from totals
where staging_sales is distinct from orders_sales
   or staging_sales is distinct from items_sales
   or staging_sales is distinct from daily_sales
