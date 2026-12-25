with a as (select sum(open_amount) as total from {{ ref('mart_open_receivables') }}),
b as (select sum(open_amount) as total from {{ ref('fct_orders') }} where open_amount > 0 and status <> 'cancelled')
select a.total, b.total from a cross join b where a.total is distinct from b.total
