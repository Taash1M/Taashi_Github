with lines as (
    select order_id, count(*) as line_count, sum(line_amount) as order_amount
    from {{ ref('stg_order_lines') }}
    group by order_id
),

paid as (
    select order_id, sum(amount) as paid_amount, min(paid_at) as first_paid_at
    from {{ ref('stg_payments') }}
    group by order_id
)

select
    o.order_id,
    o.customer_id,
    c.region,
    c.segment,
    o.status,
    o.ordered_at,
    coalesce(l.line_count, 0) as line_count,
    cast(coalesce(l.order_amount, 0) as decimal(14, 2)) as order_amount,
    cast(coalesce(p.paid_amount, 0) as decimal(14, 2)) as paid_amount,
    cast(coalesce(l.order_amount, 0) - coalesce(p.paid_amount, 0) as decimal(14, 2)) as open_amount,
    p.first_paid_at
from {{ ref('stg_orders') }} as o
left join {{ ref('stg_customers') }} as c on o.customer_id = c.customer_id
left join lines as l on o.order_id = l.order_id
left join paid as p on o.order_id = p.order_id
