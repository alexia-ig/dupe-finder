-- Step 1b tokenizer: the simplest rules that stay correct (see docs/ROADMAP.md, step 1b).
-- Lists with other separators (dashes, bullets…) are tokenized too, then excluded in
-- int_products_excluded with their reason.

with products as (
    select
        code,
        ingredients_text
    from {{ ref('stg_obf__products') }}
),

cleaned as (
    select
        code,
        -- Applied in this order on the whole list:
        -- 1. lower case, accents removed;
        -- 2. comma between two digits (1,2-hexanediol) replaced by a placeholder (U+201A,
        --    restored after the split) so it is not taken as a separator;
        -- 3. "active / inactive ingredients:" headings (US lists) become a separator;
        -- 4. [bracketed] and (parenthesized) mentions removed, wherever they are:
        --    "aqua (water)" -> "aqua", "simmondsia chinensis (jojoba) seed oil" ->
        --    "simmondsia chinensis seed oil". Two passes, for one level of nesting;
        -- 5. percentages removed: "salicylic acid 2%" -> "salicylic acid".
        regexp_replace(
            regexp_replace(
                regexp_replace(
                    regexp_replace(
                        regexp_replace(
                            regexp_replace(
                                lower(strip_accents(ingredients_text)),
                                '(\d),(\d)', '\1‚\2', 'g'
                            ),
                            '(inactive|active)\s+ingredients?\s*:', ',', 'g'
                        ),
                        '\[[^\]]*\]', ' ', 'g'
                    ),
                    '\([^()]*\)', ' ', 'g'
                ),
                '\([^()]*\)', ' ', 'g'
            ),
            '\d+(?:[.,‚]\d+)?\s*%', ' ', 'g'
        ) as cleaned_text
    from products
),

split as (
    select
        code,
        unnest(regexp_split_to_array(cleaned_text, '[,;]')) as raw_token,
        generate_subscripts(regexp_split_to_array(cleaned_text, '[,;]'), 1) as split_index
    from cleaned
),

trimmed as (
    select
        code,
        split_index,
        raw_token,
        -- Per token: keep what follows the last colon ("ingredients/sastojci: aqua"),
        -- drop an unclosed parenthesis and what follows it (its content), drop
        -- footnote marks, glue spaces around slashes, collapse spaces, trim stray
        -- punctuation.
        trim(
            regexp_replace(
                regexp_replace(
                    regexp_replace(
                        replace(
                            split_part(regexp_extract(raw_token, '[^:]*$'), '(', 1),
                            '‚', ','
                        ),
                        '[*°²³¹†‡]', '', 'g'
                    ),
                    '\s*/\s*', '/', 'g'
                ),
                '\s+', ' ', 'g'
            ),
            ' .:-'
        ) as full_token
    from split
),

first_term as (
    select
        trimmed.code,
        trimmed.split_index,
        trimmed.raw_token,
        trimmed.full_token,
        protected.inci_name is not null as is_protected_name,
        -- Slash-separated translations ("aqua/water/eau"): keep the first term,
        -- unless the whole token is a protected official name.
        case
            when protected.inci_name is not null then trimmed.full_token
            else trim(split_part(trimmed.full_token, '/', 1), ' .:-')
        end as ingredient_token
    from trimmed
    left join {{ ref('stg_seeds__protected_inci_names') }} as protected
        on trimmed.full_token = protected.inci_name
)

select
    code,
    raw_token,
    ingredient_token,
    is_protected_name,
    row_number() over (partition by code order by split_index) as ingredient_position
from first_term
where ingredient_token <> ''
