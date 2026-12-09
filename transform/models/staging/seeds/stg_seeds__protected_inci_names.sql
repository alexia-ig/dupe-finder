select lower(trim(inci_name)) as inci_name
from {{ ref('protected_inci_names') }}
