select
    'Microsoft' as service_provider_name,
    'azure' as cloud,
    "billingAccountId" as billing_account_id,
    "subscriptionId" as sub_account_id,
    cast(strptime("date", '%m/%d/%Y') as date) as charge_date,
    "meterCategory" as service_name,
    nullif("resourceId", '') as resource_id,
    "billingCurrency" as billing_currency,
    case "chargeType" when 'Refund' then 'Credit' else "chargeType" end as charge_category,
    "costInBillingCurrency" as billed_cost,
    "costInBillingCurrency" as effective_cost,
    cast(cast(coalesce(nullif("tags", ''), '{}') as json) as map(varchar, varchar)) as tags
from read_parquet('{{ var("bills") }}/azure.parquet')
