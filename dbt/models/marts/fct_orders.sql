-- One row per order. Incremental: an order is rebuilt when any of its source rows
-- arrived after the last run, so late status changes update the existing row.
{{ config(materialized='incremental', unique_key='order_id', incremental_strategy='delete+insert') }}

with items as (
    select
        order_id,
        count(*) as line_count,
        sum(quantity) as item_count,
        sum(line_amount) as order_amount,
        max(loaded_at) as loaded_at
    from {{ ref('stg_order_items') }}
    group by order_id
),

payments as (
    select
        order_id,
        sum(amount) as paid_amount,
        max(payment_method) as payment_method,
        max(loaded_at) as loaded_at
    from {{ ref('stg_payments') }}
    group by order_id
),

joined as (
    select
        orders.order_id,
        customers.customer_key,
        orders.customer_id,
        orders.ordered_at::date as order_date,
        orders.ordered_at,
        orders.status,
        payments.payment_method,
        coalesce(items.line_count, 0) as line_count,
        coalesce(items.item_count, 0) as item_count,
        coalesce(items.order_amount, 0)::decimal(18, 2) as order_amount,
        coalesce(payments.paid_amount, 0)::decimal(18, 2) as paid_amount,
        -- Revenue is recognised on delivery only.
        case when orders.status = 'delivered' then coalesce(items.order_amount, 0) else 0 end
            ::decimal(18, 2) as revenue,
        -- greatest() ignores nulls in DuckDB.
        greatest(orders.loaded_at, items.loaded_at, payments.loaded_at) as loaded_at
    from {{ ref('stg_orders') }} as orders
    left join items on orders.order_id = items.order_id
    left join payments on orders.order_id = payments.order_id
    left join {{ ref('dim_customers') }} as customers
        on orders.customer_id = customers.customer_id
        and orders.ordered_at >= customers.valid_from
        and orders.ordered_at < customers.valid_to
)

select * from joined
{% if is_incremental() %}
where loaded_at > (select coalesce(max(loaded_at), timestamp '1900-01-01') from {{ this }})
{% endif %}
