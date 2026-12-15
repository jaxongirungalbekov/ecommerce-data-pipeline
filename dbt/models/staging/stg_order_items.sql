select
    order_id::integer as order_id,
    line_number::integer as line_number,
    product_id::integer as product_id,
    quantity::integer as quantity,
    unit_price::decimal(18, 2) as unit_price,
    (quantity::integer * unit_price::decimal(18, 2))::decimal(18, 2) as line_amount,
    _loaded_at as loaded_at
from {{ source('raw', 'order_items') }}
qualify row_number() over (
    partition by order_id, line_number order by _loaded_at desc
) = 1
