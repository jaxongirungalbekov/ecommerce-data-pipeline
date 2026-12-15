-- An order can be paid in several parts, for example a voucher plus a card.
select
    order_id,
    payment_sequential::integer as payment_sequential,
    lower(trim(payment_type)) as payment_type,
    payment_value::decimal(18, 2) as payment_value,
    _loaded_at as loaded_at
from {{ source('raw', 'payments') }}
