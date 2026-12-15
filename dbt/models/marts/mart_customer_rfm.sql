-- Recency, frequency and monetary value per customer with a delivered order.
-- No quintile scores: about 97% of customers bought once, so frequency quintiles
-- would split identical customers at random.
with reference as (
    -- The data's own last day, not today: results stay reproducible.
    select max(order_date) as as_of_date from {{ ref('fct_orders') }}
)

select
    orders.customer_id,
    date_diff('day', max(orders.order_date), any_value(reference.as_of_date)) as recency_days,
    count(*) as frequency,
    sum(orders.sales_amount)::decimal(18, 2) as monetary,
    count(*) > 1 as is_repeat
from {{ ref('fct_orders') }} as orders
cross join reference
where orders.status = 'delivered'
group by orders.customer_id
