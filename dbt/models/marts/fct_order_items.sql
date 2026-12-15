-- One row per order line; Olist lists each unit as its own line.
select
    items.order_id,
    items.line_number,
    items.product_id,
    orders.customer_key,
    orders.order_date,
    orders.status,
    items.price,
    items.freight_value,
    case when orders.status = 'delivered' then items.price else 0 end
        ::decimal(18, 2) as sales_amount
from {{ ref('stg_order_items') }} as items
inner join {{ ref('fct_orders') }} as orders on items.order_id = orders.order_id
