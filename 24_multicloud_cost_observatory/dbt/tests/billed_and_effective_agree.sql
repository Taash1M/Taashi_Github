-- The Savings Plan is paid and used up day by day here, so the two views of cost have to match each month.
select "ServiceProviderName", "BillingPeriodStart", sum("BilledCost") as billed, sum("EffectiveCost") as effective
from {{ ref('focus_cost_and_usage') }}
group by all
having abs(sum("BilledCost") - sum("EffectiveCost")) > 0.01
