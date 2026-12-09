-- Every neighbour pair is explained by exactly its shared ingredients: the number of
-- rows of fct_product_similarity_ingredient equals shared_ingredient_count.
with explained as (
    select
        product_key,
        neighbor_product_key,
        count(*) as explained_count
    from {{ ref('fct_product_similarity_ingredient') }}
    group by product_key, neighbor_product_key
)

select
    similarity.product_key,
    similarity.neighbor_product_key,
    similarity.shared_ingredient_count,
    explained.explained_count
from {{ ref('fct_product_similarity') }} as similarity
left join explained
    on
        similarity.product_key = explained.product_key
        and similarity.neighbor_product_key = explained.neighbor_product_key
where explained.explained_count is distinct from similarity.shared_ingredient_count
