-- Personal columns stop here. No mart selects from the source table directly.
select customer_id, region, segment, updated_at
from {{ source('current', 'customers') }}
