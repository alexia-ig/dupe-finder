-- Top neighbours per product on the shared-formula component only (J, weighted
-- Jaccard, docs/SCORING.md). Pairs are built by joining on shared ingredients (not a
-- cross join) and only within the same sub-category and the same contains_uv_filter.
-- Same brand with J = 1 is left out: most likely the same product under a translated
-- name (full multilingual deduplication comes in phase 2). J = 1 is exact because
-- weights are decimals (see the inci_weight macro).
--   J = sum over shared ingredients of min(w) / sum over the union of max(w)
--   sum over the union of max(w) = total(A) + total(B) - sum over shared of min(w)

with product_ingredients as (
    select
        ingredients.product_key,
        ingredients.ingredient_key,
        ingredients.ingredient_weight,
        products.code,
        products.brand_key,
        products.face_care_subcategory,
        products.contains_uv_filter
    from {{ ref('fct_product_ingredient') }} as ingredients
    inner join {{ ref('dim_product') }} as products
        on ingredients.product_key = products.product_key
),

totals as (
    select
        product_key,
        sum(ingredient_weight) as total_weight
    from product_ingredients
    group by product_key
),

shared as (
    select
        reference.product_key,
        candidate.product_key as neighbor_product_key,
        reference.code,
        candidate.code as neighbor_code,
        coalesce(
            reference.brand_key <> '' and reference.brand_key = candidate.brand_key, false
        ) as is_same_brand,
        count(*) as shared_ingredient_count,
        sum(least(reference.ingredient_weight, candidate.ingredient_weight))
            as intersection_weight
    from product_ingredients as reference
    inner join product_ingredients as candidate
        on
            reference.ingredient_key = candidate.ingredient_key
            and reference.product_key <> candidate.product_key
            and reference.face_care_subcategory = candidate.face_care_subcategory
            and reference.contains_uv_filter = candidate.contains_uv_filter
    group by all
),

scored as (
    select
        shared.product_key,
        shared.neighbor_product_key,
        shared.code,
        shared.neighbor_code,
        shared.is_same_brand,
        shared.shared_ingredient_count,
        shared.intersection_weight
        / (
            reference_totals.total_weight
            + neighbor_totals.total_weight
            - shared.intersection_weight
        ) as similarity_j
    from shared
    inner join totals as reference_totals
        on shared.product_key = reference_totals.product_key
    inner join totals as neighbor_totals
        on shared.neighbor_product_key = neighbor_totals.product_key
),

ranked as (
    select
        product_key,
        neighbor_product_key,
        code,
        neighbor_code,
        shared_ingredient_count,
        similarity_j,
        -- Deterministic order: score, then shared ingredients, then barcode.
        row_number() over (
            partition by product_key
            order by similarity_j desc, shared_ingredient_count desc, neighbor_code asc
        ) as neighbor_rank
    from scored
    where not (is_same_brand and similarity_j = 1)
)

select
    product_key,
    neighbor_product_key,
    code,
    neighbor_code,
    neighbor_rank,
    similarity_j,
    shared_ingredient_count
from ranked
where neighbor_rank <= {{ var('top_k_neighbors') }}
