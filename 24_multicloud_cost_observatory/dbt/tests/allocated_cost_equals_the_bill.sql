with bill as (
    select "BillingPeriodStart" as month, cast(round(sum("EffectiveCost"), 2) as decimal(18, 2)) as total
    from {{ ref('focus_cost_and_usage') }} group by 1
),
split as (select month, sum(allocated_cost) as total from {{ ref('team_monthly_cost') }} group by 1)
select * from bill full join split using (month) where bill.total is distinct from split.total
