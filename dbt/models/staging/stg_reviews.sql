-- Some orders were reviewed more than once: keep the most recent answer.
select
    order_id,
    review_id,
    review_score::integer as review_score,
    answered_at::timestamp as answered_at,
    _loaded_at as loaded_at
from {{ source('raw', 'reviews') }}
qualify row_number() over (
    partition by order_id order by answered_at::timestamp desc, review_id
) = 1
