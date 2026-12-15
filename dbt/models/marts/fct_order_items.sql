-- One row per order line.
select
    items.order_id,
    items.line_number,
    items.product_id,
    orders.customer_key,
    orders.order_date,
    orders.status,
    items.quantity,
    items.unit_price,
    items.line_amount,
    case when orders.status = 'delivered' then items.line_amount else 0 end
        ::decimal(18, 2) as revenue
from {{ ref('stg_order_items') }} as items
inner join {{ ref('fct_orders') }} as orders on items.order_id = orders.order_id
