select day, team, provider, service from {{ ref('cost_alerts') }} group by all having count(*) > 1
