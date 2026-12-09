-- Every staged product is either searchable (dim_product) or excluded with a reason
-- (int_products_excluded), never both, never neither.
select
    staged.code,
    searchable.code is not null as is_searchable,
    excluded.code is not null as is_excluded
from {{ ref('stg_obf__products') }} as staged
left join {{ ref('dim_product') }} as searchable on staged.code = searchable.code
left join {{ ref('int_products_excluded') }} as excluded on staged.code = excluded.code
where (searchable.code is null) = (excluded.code is null)
