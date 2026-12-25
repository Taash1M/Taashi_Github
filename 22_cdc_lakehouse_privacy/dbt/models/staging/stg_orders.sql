select order_id, customer_id, status, currency, ordered_at
from {{ source('current', 'orders') }}
