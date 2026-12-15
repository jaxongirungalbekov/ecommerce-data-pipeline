-- Current state of each product.
select
    product_id::integer as product_id,
    trim(product_name) as product_name,
    category,
    unit_price::decimal(18, 2) as unit_price,
    updated_at::timestamp as updated_at
from {{ source('raw', 'products') }}
qualify row_number() over (
    partition by product_id order by updated_at::timestamp desc, _loaded_at desc
) = 1
