-- Two categories have no English translation and keep their Portuguese name.
select
    products.product_id,
    coalesce(
        replace(coalesce(translation.category_english, products.category), '_', ' '),
        'unknown'
    ) as category
from {{ source('raw', 'products') }} as products
left join {{ source('raw', 'category_translation') }} as translation
    on products.category = translation.category
