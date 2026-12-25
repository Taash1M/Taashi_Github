select order_id, line_no, sku, quantity, unit_price, cast(quantity * unit_price as decimal(14, 2)) as line_amount
from {{ source('current', 'order_lines') }}
