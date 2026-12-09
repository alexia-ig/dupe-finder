-- One row per product kept out of the search, with a single reason (first rule that
-- applies, in this order): other separators, too few ingredients, brand + name
-- duplicate. Every product of stg_obf__products is either here or in dim_product.

with products as (
    select
        code,
        ingredients_text,
        brand_key,
        product_name_key,
        last_modified_at
    from {{ ref('stg_obf__products') }}
),

token_counts as (
    select
        code,
        count(*) as ingredient_count
    from {{ ref('int_ingredients_tokenized') }}
    group by code
),

list_checks as (
    select
        products.code,
        products.brand_key,
        products.product_name_key,
        products.last_modified_at,
        coalesce(token_counts.ingredient_count, 0) as ingredient_count,
        -- Fewer than 5 comma items but another separator: the list was not split.
        coalesce(token_counts.ingredient_count, 0) < 5
        and regexp_matches(
            products.ingredients_text, '\s[-–]\s|\.\s|[•·،]|\n|\|'
        ) as has_other_separator
    from products
    left join token_counts on products.code = token_counts.code
),

list_exclusions as (
    select
        code,
        case
            when has_other_separator then 'non_comma_separator'
            when ingredient_count < {{ var('min_ingredient_count') }}
                then 'too_few_ingredients'
        end as exclusion_reason,
        'ingredient_count=' || ingredient_count as exclusion_detail
    from list_checks
),

duplicate_ranking as (
    -- Only among products whose list is usable, and only when both brand and name
    -- are known (two unbranded "day cream" are not the same product).
    select
        list_checks.code,
        first_value(list_checks.code) over brand_name as kept_code,
        row_number() over brand_name as duplicate_rank
    from list_checks
    inner join list_exclusions on list_checks.code = list_exclusions.code
    where
        list_exclusions.exclusion_reason is null
        and list_checks.brand_key <> ''
        and list_checks.product_name_key <> ''
    window brand_name as (
        partition by list_checks.brand_key, list_checks.product_name_key
        order by list_checks.last_modified_at desc, list_checks.code asc
    )
)

select
    code,
    exclusion_reason,
    exclusion_detail
from list_exclusions
where exclusion_reason is not null

union all

select
    code,
    'duplicate_brand_name' as exclusion_reason,
    'kept_code=' || kept_code as exclusion_detail
from duplicate_ranking
where duplicate_rank > 1
