-- One row per customer change event (not per customer).
select
    customer_id::integer as customer_id,
    trim(full_name) as full_name,
    lower(trim(email)) as email,
    coalesce(nullif(trim(city), ''), 'Unknown') as city,
    created_at::timestamp as created_at,
    updated_at::timestamp as updated_at
from {{ source('raw', 'customers') }}
qualify row_number() over (
    partition by customer_id, updated_at order by _loaded_at desc
) = 1
