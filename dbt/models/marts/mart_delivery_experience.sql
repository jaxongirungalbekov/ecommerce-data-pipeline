-- How review scores vary with delivery against the date promised to the customer.
with bucketed as (
    select
        case
            when days_after_estimate < -7 then 1
            when days_after_estimate <= 0 then 2
            when days_after_estimate <= 7 then 3
            else 4
        end as bucket_order,
        review_score
    from {{ ref('fct_orders') }}
    where status = 'delivered' and days_after_estimate is not null
)

select
    bucket_order,
    case bucket_order
        when 1 then 'Over 7 days early'
        when 2 then 'Up to 7 days early'
        when 3 then '1 to 7 days late'
        else 'Over 7 days late'
    end as delivery_bucket,
    count(*) as orders,
    count(review_score) as reviewed_orders,
    avg(review_score) as average_review
from bucketed
group by bucket_order
