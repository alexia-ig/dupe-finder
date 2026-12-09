-- One row per product and master ingredient. When two tokens map to the same
-- ingredient (e.g. "aqua" and "water"), the first position is kept.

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
)

select
    product_key,
    {{ dbt_utils.generate_surrogate_key(['ingredient_name']) }} as ingredient_key,
    code,
    ingredient_name,
    ingredient_position,
    match_method,
    {{ inci_weight('ingredient_position') }} as ingredient_weight
from first_position
