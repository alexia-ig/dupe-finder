-- Neighbours always share the sub-category and the contains_uv_filter value of the
-- reference product.
select
    similarity.product_key,
    similarity.neighbor_product_key
from {{ ref('fct_product_similarity') }} as similarity
inner join {{ ref('dim_product') }} as reference
    on similarity.product_key = reference.product_key
inner join {{ ref('dim_product') }} as neighbor
    on similarity.neighbor_product_key = neighbor.product_key
where
    reference.face_care_subcategory <> neighbor.face_care_subcategory
    or reference.contains_uv_filter <> neighbor.contains_uv_filter
