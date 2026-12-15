-- SCD type 2: one row per customer version, valid on [valid_from, valid_to).
select
    md5(customer_id::varchar || '|' || updated_at::varchar) as customer_key,
    customer_id,
    full_name,
    email,
    city,
    created_at,
    updated_at as valid_from,
    coalesce(
        lead(updated_at) over (partition by customer_id order by updated_at),
        timestamp '9999-12-31'
    ) as valid_to,
    lead(updated_at) over (partition by customer_id order by updated_at) is null as is_current
from {{ ref('stg_customers') }}
