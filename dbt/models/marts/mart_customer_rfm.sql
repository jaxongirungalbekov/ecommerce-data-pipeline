-- Recency / frequency / monetary segments for customers with a delivered order.
with reference as (
    -- The data's own last day, not today: results stay reproducible.
    select max(order_date) as as_of_date from {{ ref('fct_orders') }}
),

metrics as (
    select
        orders.customer_id,
        date_diff('day', max(orders.order_date), any_value(reference.as_of_date)) as recency_days,
        count(*) as frequency,
        sum(orders.revenue)::decimal(18, 2) as monetary
    from {{ ref('fct_orders') }} as orders
    cross join reference
    where orders.status = 'delivered'
    group by orders.customer_id
),

scored as (
    select
        *,
        ntile(5) over (order by recency_days desc, customer_id) as r_score,
        ntile(5) over (order by frequency, customer_id) as f_score,
        ntile(5) over (order by monetary, customer_id) as m_score
    from metrics
)

select
    scored.*,
    customers.city,
    case
        when r_score >= 4 and f_score >= 4 then 'Champions'
        when f_score >= 4 then 'At risk'
        when r_score >= 4 then 'Promising'
        when r_score <= 2 then 'Dormant'
        else 'Regular'
    end as segment
from scored
left join {{ ref('dim_customers') }} as customers
    on scored.customer_id = customers.customer_id and customers.is_current
