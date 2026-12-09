-- One row per product and master ingredient. When two tokens map to the same
-- ingredient (e.g. "aqua" and "water"), the first position is kept.
-- Two weights: position only (w(p)), and position x rarity (w(p) x idf ^ idf_power).

with searchable_tokens as (
    select
        products.product_key,
        tokens.code,
        tokens.ingredient_name,
        tokens.ingredient_position,
        tokens.match_method
    from {{ ref('int_ingredients_matched') }} as tokens
    inner join {{ ref('dim_product') }} as products on tokens.code = products.code
),

first_position as (
    select
        product_key,
        code,
        ingredient_name,
        min(ingredient_position) as ingredient_position,
        arg_min(match_method, ingredient_position) as match_method
    from searchable_tokens
    group by product_key, code, ingredient_name
),

product_total as (
    select count(*) as searchable_product_count
    from {{ ref('dim_product') }}
),

with_frequency as (
    select
        first_position.product_key,
        first_position.code,
        first_position.ingredient_name,
        first_position.ingredient_position,
        first_position.match_method,
        product_total.searchable_product_count,
        -- One row per product and ingredient here, so the count is df.
        count(*) over (partition by first_position.ingredient_name) as product_count
    from first_position
    cross join product_total
),

weighted as (
    select
        product_key,
        code,
        ingredient_name,
        ingredient_position,
        match_method,
        product_count,
        product_count < {{ var('idf_min_product_count') }} as is_corpus_singleton,
        {{ inci_weight('ingredient_position') }} as ingredient_weight,
        {{ inci_idf('product_count', 'searchable_product_count') }} as idf
    from with_frequency
)

select
    product_key,
    {{ dbt_utils.generate_surrogate_key(['ingredient_name']) }} as ingredient_key,
    code,
    ingredient_name,
    ingredient_position,
    match_method,
    ingredient_weight,
    product_count,
    is_corpus_singleton,
    idf,
    {{ rarity_weight('ingredient_weight', 'idf') }} as rarity_weight
from weighted
