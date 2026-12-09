-- Same brand and J = 1 is most likely the same product under a translated name:
-- never proposed as a neighbour.
select
    similarity.product_key,
    similarity.neighbor_product_key
from {{ ref('fct_product_similarity') }} as similarity
inner join {{ ref('dim_product') }} as reference
    on similarity.product_key = reference.product_key
inner join {{ ref('dim_product') }} as neighbor
    on similarity.neighbor_product_key = neighbor.product_key
where
    similarity.similarity_j = 1
    and reference.brand_key <> ''
    and reference.brand_key = neighbor.brand_key
