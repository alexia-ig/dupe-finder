-- Products available to the search: every staged product that is not in
-- int_products_excluded, with its UV-filter flag (two signals, kept apart for lineage).

with products as (
    select
        code,
        product_name,
        brands,
        brand_key,
        face_care_subcategory,
        quantity,
        ingredients_lang,
        last_modified_at
    from {{ ref('stg_obf__products') }} as staged
    where not exists (
        select 1
        from {{ ref('int_products_excluded') }} as excluded_products
        where excluded_products.code = staged.code
    )
),

ingredient_counts as (
    select
        code,
        count(distinct ingredient_name) as ingredient_count
    from {{ ref('int_ingredients_matched') }}
    group by code
),

uv_by_ingredients as (
    select distinct tokens.code
    from {{ ref('int_ingredients_matched') }} as tokens
    inner join {{ ref('stg_seeds__uv_filters') }} as uv_filters
        on tokens.ingredient_token = uv_filters.uv_filter_name
),

flagged as (
    select
        products.code,
        products.product_name,
        products.brands,
        products.brand_key,
        products.face_care_subcategory,
        products.quantity,
        products.ingredients_lang,
        products.last_modified_at,
        ingredient_counts.ingredient_count,
        uv_by_ingredients.code is not null as has_uv_filter_ingredient,
        -- spf / lsf / fps as a whole word, digits allowed right after ("SPF30").
        coalesce(
            regexp_matches(lower(products.product_name), '\b(spf|lsf|fps)\d*\b'), false
        ) as has_spf_in_name
    from products
    inner join ingredient_counts on products.code = ingredient_counts.code
    left join uv_by_ingredients on products.code = uv_by_ingredients.code
)

select
    {{ dbt_utils.generate_surrogate_key(['code']) }} as product_key,
    code,
    product_name,
    brands,
    brand_key,
    face_care_subcategory,
    quantity,
    ingredients_lang,
    last_modified_at,
    ingredient_count,
    has_uv_filter_ingredient,
    has_spf_in_name,
    has_uv_filter_ingredient or has_spf_in_name as contains_uv_filter,
    'https://world.openbeautyfacts.org/product/' || code as obf_url,
    -- Search key for the API: brand and name, lower case, no accents, spaces collapsed.
    trim(
        regexp_replace(
            lower(strip_accents(coalesce(brands, '') || ' ' || coalesce(product_name, ''))),
            '\s+', ' ', 'g'
        )
    ) as search_text
from flagged
