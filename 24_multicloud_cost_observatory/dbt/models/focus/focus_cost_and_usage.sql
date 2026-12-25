-- One table in FOCUS column names. Team is ours, so it carries the x_ prefix that FOCUS asks for.
with unioned as (
    select * from {{ ref('stg_aws') }}
    union all by name
    select * from {{ ref('stg_azure') }}
    union all by name
    select * from {{ ref('stg_gcp') }}
)

select
    u.service_provider_name as "ServiceProviderName",
    u.billing_account_id as "BillingAccountId",
    u.sub_account_id as "SubAccountId",
    u.charge_date as "ChargePeriodStart",
    u.charge_date + 1 as "ChargePeriodEnd",
    cast(date_trunc('month', u.charge_date) as date) as "BillingPeriodStart",
    u.charge_category as "ChargeCategory",
    u.service_name as "ServiceName",
    s.service_category as "ServiceCategory",
    u.resource_id as "ResourceId",
    u.billing_currency as "BillingCurrency",
    cast(u.billed_cost as decimal(18, 6)) as "BilledCost",
    cast(u.effective_cost as decimal(18, 6)) as "EffectiveCost",
    u.tags as "Tags",
    coalesce({{ team_from_tags('u.tags') }}, 'untagged') as "x_Team"
from unioned as u
left join {{ ref('service_categories') }} as s on u.cloud = s.cloud and u.service_name = s.native_service
