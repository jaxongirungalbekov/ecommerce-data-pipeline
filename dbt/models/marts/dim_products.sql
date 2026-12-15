-- SCD type 1. The price actually charged is kept on fct_order_items.
select
    product_id,
    product_name,
    category,
    unit_price as current_unit_price,
    updated_at
from {{ ref('stg_products') }}
