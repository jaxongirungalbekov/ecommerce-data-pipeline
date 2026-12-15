select
    order_id,
    line_number::integer as line_number,
    product_id,
    price::decimal(18, 2) as price,
    freight_value::decimal(18, 2) as freight_value,
    _loaded_at as loaded_at
from {{ source('raw', 'order_items') }}
