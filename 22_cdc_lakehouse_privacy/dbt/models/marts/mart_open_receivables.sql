-- What finance is still owed, by region and age. The as-of date is the newest order, so reruns agree.
with as_of as (select max(ordered_at) as as_of from {{ ref('fct_orders') }})

select
    region,
    case
        when date_diff('day', ordered_at, as_of) <= 30 then '0-30 days'
        when date_diff('day', ordered_at, as_of) <= 60 then '31-60 days'
        else 'over 60 days'
    end as age_band,
    count(*) as open_orders,
    sum(open_amount) as open_amount
from {{ ref('fct_orders') }}
cross join as_of
where open_amount > 0 and status <> 'cancelled'
group by region, age_band
