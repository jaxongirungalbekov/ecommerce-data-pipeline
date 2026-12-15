-- SCD type 2: one row per customer location, valid on [valid_from, valid_to).
-- The source has no change log, so a move shows up with the first order placed
-- from the new city.
with sightings as (
    select
        *,
        lag(city || '|' || state_code) over (
            partition by customer_id order by seen_at, order_customer_id
        ) as previous_location
    from {{ ref('stg_customers') }}
),

versions as (
    select customer_id, city, state_code, seen_at as valid_from
    from sightings
    where previous_location is distinct from city || '|' || state_code
)

select
    md5(versions.customer_id || '|' || versions.valid_from::varchar) as customer_key,
    versions.customer_id,
    versions.city,
    versions.state_code,
    states.state_name,
    versions.valid_from,
    coalesce(
        lead(versions.valid_from) over (
            partition by versions.customer_id order by versions.valid_from
        ),
        timestamp '9999-12-31'
    ) as valid_to,
    valid_to = timestamp '9999-12-31' as is_current
from versions
left join {{ ref('brazil_states') }} as states on versions.state_code = states.state_code
