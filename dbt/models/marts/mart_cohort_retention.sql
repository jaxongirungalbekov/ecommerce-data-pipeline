-- Share of each first-order-month cohort that ordered again N months later.
with activity as (
    select distinct
        customer_id,
        date_trunc('month', order_date)::date as order_month
    from {{ ref('fct_orders') }}
    where status not in ('canceled', 'unavailable')
),

cohorts as (
    select
        customer_id,
        order_month,
        min(order_month) over (partition by customer_id) as cohort_month
    from activity
),

counts as (
    select
        cohort_month,
        date_diff('month', cohort_month, order_month) as months_since_first,
        count(*) as active_customers
    from cohorts
    group by 1, 2
)

select
    *,
    first_value(active_customers) over (
        partition by cohort_month order by months_since_first
    ) as cohort_size,
    round(active_customers / cohort_size, 4) as retention_rate
from counts
