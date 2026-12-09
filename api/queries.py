"""SQL run by the API. Parameterized only, never formatted with user input.

The API computes nothing: scores, labels, normalized names and the ranking of shared
ingredients all come from the dbt marts. These queries only select and join.
"""

from __future__ import annotations

from typing import Final

# Same normalization as dim_product.search_text: lower case, no accents.
_NORMALIZE: Final = "lower(strip_accents(?))"

PRODUCT_COUNT: Final = "select count(*) as product_count from dim_product"

SEARCH_TEMPLATE: Final = """
select code, product_name, brands, face_care_subcategory
from dim_product
where {conditions}
order by
    -- Names or brands starting with the query first, then alphabetical.
    not (
        starts_with(search_text, {normalize})
        or starts_with(lower(strip_accents(coalesce(product_name, ''))), {normalize})
    ),
    lower(product_name) nulls last,
    code
limit ?
"""


def search_sql(term_count: int) -> str:
    """Search query: every term must appear in search_text (one placeholder per term)."""
    conditions = " and ".join([f"contains(search_text, {_NORMALIZE})"] * term_count)
    return SEARCH_TEMPLATE.format(conditions=conditions, normalize=_NORMALIZE)


PRODUCT: Final = """
select
    code, product_name, brands, face_care_subcategory, contains_uv_filter,
    ingredient_count, obf_url
from dim_product
where code = ?
"""

PRODUCT_INGREDIENTS: Final = """
select ingredient_position, ingredient_name, match_method
from fct_product_ingredient
where code = ?
order by ingredient_position
"""

DUPES: Final = """
select
    similarity.neighbor_rank,
    neighbor.code,
    neighbor.product_name,
    neighbor.brands,
    neighbor.face_care_subcategory,
    neighbor.obf_url,
    similarity.similarity_score,
    similarity.similarity_level,
    similarity.similarity_label,
    similarity.similarity_j_idf,
    similarity.similarity_j,
    similarity.shared_ingredient_count
from fct_product_similarity as similarity
inner join dim_product as neighbor
    on similarity.neighbor_product_key = neighbor.product_key
where similarity.code = ? and similarity.neighbor_rank <= ?
order by similarity.neighbor_rank
"""

DUPES_SHARED_INGREDIENTS: Final = """
select
    similarity.neighbor_code,
    shared.ingredient_name,
    shared.ingredient_position,
    shared.neighbor_ingredient_position
from fct_product_similarity as similarity
inner join fct_product_similarity_ingredient as shared
    on
        similarity.product_key = shared.product_key
        and similarity.neighbor_product_key = shared.neighbor_product_key
where
    similarity.code = ?
    and similarity.neighbor_rank <= ?
    and shared.contribution_rank <= ?
order by similarity.neighbor_rank, shared.contribution_rank
"""
