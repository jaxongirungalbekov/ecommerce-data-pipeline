-- Latest known state of each order: drops re-delivered rows and older statuses.
select
    order_id::integer as order_id,
    customer_id::integer as customer_id,
    lower(trim(status)) as status,
    ordered_at::timestamp as ordered_at,
    updated_at::timestamp as updated_at,
    _loaded_at as loaded_at
from {{ source('raw', 'orders') }}
qualify row_number() over (
    partition by order_id order by updated_at::timestamp desc, _loaded_at desc
) = 1
