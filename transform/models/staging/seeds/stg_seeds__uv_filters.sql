select
    lower(trim(uv_filter_name)) as uv_filter_name,
    lower(trim(inci_name)) as inci_name
from {{ ref('uv_filters') }}
