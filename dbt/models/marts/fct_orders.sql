-- One row per order. Incremental: an order is rebuilt when any of its source rows
-- arrived after the last run, so a later delivery or review updates the existing row.
{{ config(materialized='incremental', unique_key='order_id', incremental_strategy='delete+insert') }}

with items as (
    select
        order_id,
        count(*) as item_count,
        sum(price) as items_amount,
        sum(freight_value) as freight_amount,
        max(loaded_at) as loaded_at
    from {{ ref('stg_order_items') }}
    group by order_id
),

payments as (
    select order_id, sum(payment_value) as paid_amount, max(loaded_at) as loaded_at
    from {{ ref('stg_payments') }}
    group by order_id
),

joined as (
    select
        orders.order_id,
        customers.customer_key,
        customers.customer_id,
        orders.purchased_at::date as order_date,
        orders.purchased_at,
        orders.delivered_at,
        orders.estimated_delivery_date,
        orders.status,
        date_diff('day', orders.estimated_delivery_date, orders.delivered_at::date)
            as days_after_estimate,
        days_after_estimate > 0 as is_late,
        reviews.review_score,
        coalesce(items.item_count, 0) as item_count,
        coalesce(items.items_amount, 0)::decimal(18, 2) as items_amount,
        coalesce(items.freight_amount, 0)::decimal(18, 2) as freight_amount,
        coalesce(payments.paid_amount, 0)::decimal(18, 2) as paid_amount,
        -- Sales count on delivery and exclude freight.
        case when orders.status = 'delivered' then coalesce(items.items_amount, 0) else 0 end
            ::decimal(18, 2) as sales_amount,
        -- greatest() ignores nulls in DuckDB.
        greatest(orders.loaded_at, items.loaded_at, payments.loaded_at, reviews.loaded_at)
            as loaded_at
    from {{ ref('stg_orders') }} as orders
    left join {{ ref('stg_customers') }} as sightings
        on orders.order_customer_id = sightings.order_customer_id
    left join {{ ref('dim_customers') }} as customers
        on sightings.customer_id = customers.customer_id
        and orders.purchased_at >= customers.valid_from
        and orders.purchased_at < customers.valid_to
    left join items on orders.order_id = items.order_id
    left join payments on orders.order_id = payments.order_id
    left join {{ ref('stg_reviews') }} as reviews on orders.order_id = reviews.order_id
)

select * from joined
{% if is_incremental() %}
where loaded_at > (select coalesce(max(loaded_at), timestamp '1900-01-01') from {{ this }})
{% endif %}
