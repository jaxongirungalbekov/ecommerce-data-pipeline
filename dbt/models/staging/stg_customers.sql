-- Olist issues a new customer_id for every order; customer_unique_id is the person.
-- So this is one row per order-time sighting of a customer.
select
    customer_id as order_customer_id,
    customer_unique_id as customer_id,
    lower(trim(customer_city)) as city,
    upper(trim(customer_state)) as state_code,
    seen_at::timestamp as seen_at
from {{ source('raw', 'customers') }}
qualify row_number() over (partition by customer_id order by _loaded_at desc) = 1
