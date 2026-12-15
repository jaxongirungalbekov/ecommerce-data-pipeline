-- Payments should equal items plus freight on delivered orders. The source itself
-- disagrees on about 0.3% of them, so this fails only if the share passes 0.5%,
-- which would point to a join or load problem.
select
    count(*) filter (where abs(items_amount + freight_amount - paid_amount) > 0.01) as mismatched,
    count(*) as delivered
from {{ ref('fct_orders') }}
where status = 'delivered'
having mismatched > delivered * 0.005
