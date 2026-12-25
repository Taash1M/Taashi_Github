-- Compare each day with the same weekday in the last five weeks. The median ignores one bad week, and the
-- same weekday keeps quiet weekends from looking like savings and Mondays from looking like incidents.
with daily as (
    select
        "ChargePeriodStart" as day, "x_Team" as team, "ServiceProviderName" as provider, "ServiceName" as service,
        cast(sum("EffectiveCost") as double) as cost
    from {{ ref('focus_cost_and_usage') }}
    where "ChargeCategory" = 'Usage' and "x_Team" not in ('shared', 'untagged')
    group by all
),

expected as (
    select
        now.day, now.team, now.provider, now.service, now.cost,
        median(past.cost) as usual,
        count(*) as weeks
    from daily as now
    inner join daily as past
        on now.team = past.team and now.provider = past.provider and now.service = past.service
        and past.day in (now.day - 7, now.day - 14, now.day - 21, now.day - 28, now.day - 35)
    group by all
),

noise as (
    -- How far this series normally strays from its usual value, from the 28 days before.
    select
        e.*,
        median(abs(e.cost / e.usual - 1)) over (
            partition by e.team, e.provider, e.service order by e.day rows between 28 preceding and 1 preceding
        ) as usual_error
    from expected as e
    where e.usual > 0 and e.weeks >= 4
)

select
    day, team, provider, service,
    round(cost, 2) as cost,
    round(usual, 2) as usual,
    round(cost - usual, 2) as extra,
    round((cost / usual - 1) / greatest(1.4826 * usual_error, 0.02), 1) as score
from noise
where
    cost / usual >= {{ var('alert_ratio') }}
    and cost - usual >= {{ var('alert_dollars') }}
    and (cost / usual - 1) / greatest(1.4826 * usual_error, 0.02) >= {{ var('alert_score') }}
