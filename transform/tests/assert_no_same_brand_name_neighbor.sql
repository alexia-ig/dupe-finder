-- docs/SCORING.md: same brand and same normalized name is the same product, never a
-- neighbour (guaranteed upstream by the duplicate exclusion).
select
    similarity.product_key,
    similarity.neighbor_product_key
from {{ ref('fct_product_similarity') }} as similarity
inner join {{ ref('stg_obf__products') }} as reference
    on similarity.code = reference.code
inner join {{ ref('stg_obf__products') }} as neighbor
    on similarity.neighbor_code = neighbor.code
where
    reference.brand_key <> ''
    and reference.product_name_key <> ''
    and reference.brand_key = neighbor.brand_key
    and reference.product_name_key = neighbor.product_name_key
