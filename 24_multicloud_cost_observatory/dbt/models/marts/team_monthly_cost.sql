-- Shared and untagged cost is split over the teams by their own spend that month. Rounding to cents
-- leaves a few cents over, and those go to the largest remainders, so the split equals the bill.
with monthly as (
    select "BillingPeriodStart" as month, "x_Team" as team, sum("EffectiveCost") as cost
    from {{ ref('focus_cost_and_usage') }}
    group by all
),

direct as (select * from monthly where team not in ('shared', 'untagged')),
bill as (select month, round(sum(cost), 2) as total from monthly group by month),
pool as (select month, sum(cost) as cost from monthly where team in ('shared', 'untagged') group by month),

exact as (
    select
        d.month, d.team, d.cost as direct_cost,
        d.cost + coalesce(p.cost, 0) * d.cost / sum(d.cost) over (partition by d.month) as cost
    from direct as d
    left join pool as p using (month)
),

floored as (
    select *, floor(cost * 100) / 100 as cents_down, cost * 100 - floor(cost * 100) as remainder
    from exact
),

ranked as (
    select
        f.*, b.total,
        row_number() over (partition by f.month order by f.remainder desc, f.team) as position,
        round((b.total - sum(f.cents_down) over (partition by f.month)) * 100) as cents_over
    from floored as f
    inner join bill as b using (month)
)

select
    month,
    team,
    cast(round(direct_cost, 2) as decimal(18, 2)) as direct_cost,
    cast(cents_down + case when position <= cents_over then 0.01 else 0 end as decimal(18, 2)) as allocated_cost
from ranked
