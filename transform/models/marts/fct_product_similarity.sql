-- Top neighbours per product on the shared-formula component (J, weighted Jaccard,
-- docs/SCORING.md), computed twice:
--   similarity_j_idf: weights w(p) x idf ^ idf_power (rarity weighting, step 1b+),
--                     used for ranking;
--   similarity_j:     weights w(p) only (step 1b), kept for comparison.
-- Pairs are built by joining on shared ingredients (not a cross join) and only within
-- the same sub-category and the same contains_uv_filter.
--   J = sum over shared ingredients of min(w) / sum over the union of max(w)
--   sum over the union of max(w) = total(A) + total(B) - sum over shared of min(w)
-- Same brand with J = 1 (identical formula, position weights) is left out: most likely
-- the same product under a translated name (full multilingual deduplication comes in
-- phase 2). J = 1 is exact because weights are decimals (see the inci_weight macro).

with product_ingredients as (
    select
        ingredients.product_key,
        ingredients.ingredient_key,
        ingredients.ingredient_weight,
        ingredients.rarity_weight,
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
        sum(ingredient_weight) as total_weight,
        sum(rarity_weight) as total_rarity_weight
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
            as intersection_weight,
        sum(least(reference.rarity_weight, candidate.rarity_weight))
            as intersection_rarity_weight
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
        ) as similarity_j,
        -- nullif: a union of zero rarity weight (only ingredients found everywhere or
        -- in a single product) has no meaningful J; the pair is dropped below.
        shared.intersection_rarity_weight
        / nullif(
            reference_totals.total_rarity_weight
            + neighbor_totals.total_rarity_weight
            - shared.intersection_rarity_weight,
            0
        ) as similarity_j_idf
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
        similarity_j_idf,
        -- Deterministic order: rarity score, position score, shared ingredients, barcode.
        row_number() over (
            partition by product_key
            order by
                similarity_j_idf desc,
                similarity_j desc,
                shared_ingredient_count desc,
                neighbor_code asc
        ) as neighbor_rank
    from scored
    where
        similarity_j_idf is not null
        and not (is_same_brand and similarity_j = 1)
)

select
    product_key,
    neighbor_product_key,
    code,
    neighbor_code,
    neighbor_rank,
    similarity_j_idf,
    similarity_j,
    shared_ingredient_count,
    -- Score 0-100 (step 1c: J with rarity weights only), for ranking and the API. Not a
    -- percentage of resemblance; the interface shows the label instead (docs/SCORING.md).
    cast(round(100 * similarity_j_idf) as integer) as similarity_score,
    -- Provisional thresholds (vars), to be tuned at step 1d.
    case
        when similarity_j_idf >= {{ var('label_very_close_min') }} then 'very_close'
        when similarity_j_idf >= {{ var('label_close_min') }} then 'close'
        when similarity_j_idf >= {{ var('label_somewhat_close_min') }} then 'somewhat_close'
    end as similarity_level,
    case
        when similarity_j_idf >= {{ var('label_very_close_min') }} then 'Très proche'
        when similarity_j_idf >= {{ var('label_close_min') }} then 'Proche'
        when similarity_j_idf >= {{ var('label_somewhat_close_min') }} then 'Assez proche'
    end as similarity_label
from ranked
where neighbor_rank <= {{ var('top_k_neighbors') }}
