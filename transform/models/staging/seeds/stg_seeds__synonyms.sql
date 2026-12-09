select
    reason,
    lower(trim(synonym)) as synonym_name,
    lower(trim(inci_name)) as inci_name
from {{ ref('synonyms') }}
