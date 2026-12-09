-- Master ingredients seen in searchable products (step 1b: no CosIng yet).

select
    ingredient_key,
    ingredient_name,
    count(*) as product_count,
    any_value(idf) as idf,
    any_value(is_corpus_singleton) as is_corpus_singleton,
    bool_or(match_method = 'synonym') as has_synonym_match
from {{ ref('fct_product_ingredient') }}
group by ingredient_key, ingredient_name
