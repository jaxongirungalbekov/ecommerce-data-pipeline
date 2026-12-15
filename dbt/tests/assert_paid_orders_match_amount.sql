-- Delivered orders must be paid in full.
select order_id, order_amount, paid_amount
from {{ ref('fct_orders') }}
where status = 'delivered' and order_amount <> paid_amount
