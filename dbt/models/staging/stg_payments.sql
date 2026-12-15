select
    payment_id::integer as payment_id,
    order_id::integer as order_id,
    lower(trim(method)) as payment_method,
    amount::decimal(18, 2) as amount,
    paid_at::timestamp as paid_at,
    _loaded_at as loaded_at
from {{ source('raw', 'payments') }}
qualify row_number() over (
    partition by payment_id order by _loaded_at desc
) = 1
