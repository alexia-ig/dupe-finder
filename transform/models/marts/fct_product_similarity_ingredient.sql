-- Explanation of each neighbour pair: one row per pair of fct_product_similarity and
-- shared ingredient, ranked by contribution to J with rarity weights (the smaller of
-- the two rarity weights, as in the J numerator). The API shows the first ones.

with pairs as (
    select
        product_key,
        neighbor_product_key
    from {{ ref('fct_product_similarity') }}
),

ingredients as (
    select
        product_key,
        ingredient_key,
        ingredient_name,
        ingredient_position,
        rarity_weight
    from {{ ref('fct_product_ingredient') }}
),

shared as (
    select
        pairs.product_key,
        pairs.neighbor_product_key,
        reference.ingredient_key,
        reference.ingredient_name,
        reference.ingredient_position,
        neighbor.ingredient_position as neighbor_ingredient_position,
        least(reference.rarity_weight, neighbor.rarity_weight) as contribution_weight
    from pairs
    inner join ingredients as reference
        on pairs.product_key = reference.product_key
    inner join ingredients as neighbor
        on
            pairs.neighbor_product_key = neighbor.product_key
            and reference.ingredient_key = neighbor.ingredient_key
)

select
    product_key,
    neighbor_product_key,
    ingredient_key,
    ingredient_name,
    ingredient_position,
    neighbor_ingredient_position,
    contribution_weight,
    -- Deterministic: contribution, then position in the reference product, then name.
    row_number() over (
        partition by product_key, neighbor_product_key
        order by contribution_weight desc, ingredient_position asc, ingredient_name asc
    ) as contribution_rank
from shared
