-- Latest known state of each order. File names sort by month, so the greatest one
-- holds the newest snapshot.
select
    order_id,
    customer_id as order_customer_id,
    lower(trim(status)) as status,
    purchased_at::timestamp as purchased_at,
    approved_at::timestamp as approved_at,
    shipped_at::timestamp as shipped_at,
    delivered_at::timestamp as delivered_at,
    estimated_delivery_date::date as estimated_delivery_date,
    _loaded_at as loaded_at
from {{ source('raw', 'orders') }}
qualify row_number() over (partition by order_id order by _source_file desc) = 1
