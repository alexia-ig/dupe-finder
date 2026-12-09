-- Step 1b matching: a token is either mapped through the synonym seed, or taken as
-- its own master name (identity). Validation against CosIng (method exact) comes in
-- phase 2.

with tokens as (
    select
        code,
        ingredient_position,
        ingredient_token
    from {{ ref('int_ingredients_tokenized') }}
),

synonyms as (
    select
        synonym_name,
        inci_name
    from {{ ref('stg_seeds__synonyms') }}
)

select
    tokens.code,
    tokens.ingredient_position,
    tokens.ingredient_token,
    coalesce(synonyms.inci_name, tokens.ingredient_token) as ingredient_name,
    case
        when synonyms.synonym_name is not null then 'synonym'
        else 'identity'
    end as match_method
from tokens
left join synonyms on tokens.ingredient_token = synonyms.synonym_name
