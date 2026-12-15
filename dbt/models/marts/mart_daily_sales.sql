-- One row per calendar day of purchase, including days without orders.
select
    dates.date_day as order_date,
    dates.is_weekend,
    count(orders.order_id) as total_orders,
    count(orders.order_id) filter (where orders.status = 'delivered') as delivered_orders,
    count(orders.order_id) filter (where orders.status = 'canceled') as canceled_orders,
    coalesce(sum(orders.sales_amount), 0)::decimal(18, 2) as sales_amount
from {{ ref('dim_date') }} as dates
left join {{ ref('fct_orders') }} as orders on dates.date_day = orders.order_date
group by dates.date_day, dates.is_weekend
