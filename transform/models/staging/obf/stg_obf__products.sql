with source as (
    select * from {{ source('obf', 'face_care') }}
),

renamed as (
    select
        code,
        categories_tags,
        face_care_subcategory,
        ingredients_text,
        ingredients_lang,
        lang as product_lang,
        nullif(trim(product_name), '') as product_name,
        nullif(trim(brands), '') as brands,
        nullif(trim(quantity), '') as quantity,
        -- OBF stores a Unix time in seconds; make_timestamp takes microseconds (UTC).
        make_timestamp(last_modified_t * 1000000) as last_modified_at
    from source
)

select
    *,
    -- Keys for the "same brand + same name" uniqueness rule (same normalization as
    -- the 1a audit): lower case, trimmed, inner whitespace collapsed.
    lower(trim(regexp_replace(coalesce(brands, ''), '\s+', ' ', 'g'))) as brand_key,
    lower(trim(regexp_replace(coalesce(product_name, ''), '\s+', ' ', 'g'))) as product_name_key
from renamed
