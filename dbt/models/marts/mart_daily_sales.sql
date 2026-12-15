-- One row per calendar day, including days without orders.
select
    dates.date_day as order_date,
    dates.is_weekend,
    count(orders.order_id) as total_orders,
    count(orders.order_id) filter (where orders.status = 'delivered') as completed_orders,
    count(orders.order_id) filter (where orders.status = 'cancelled') as cancelled_orders,
    count(orders.order_id) filter (where orders.status = 'returned') as returned_orders,
    count(distinct orders.customer_id) as active_customers,
    coalesce(sum(orders.revenue), 0)::decimal(18, 2) as revenue
from {{ ref('dim_date') }} as dates
left join {{ ref('fct_orders') }} as orders on dates.date_day = orders.order_date
group by dates.date_day, dates.is_weekend
