-- The cost column is before credits. Summing it alone overstates the bill.
select
    'Google Cloud' as service_provider_name,
    'gcp' as cloud,
    billing_account_id,
    project.id as sub_account_id,
    cast(usage_start_time at time zone 'UTC' as date) as charge_date,
    service.description as service_name,
    resource.name as resource_id,
    currency as billing_currency,
    'Usage' as charge_category,
    cost + coalesce(list_sum(list_transform(credits, lambda c: c.amount)), 0) as billed_cost,
    cost + coalesce(list_sum(list_transform(credits, lambda c: c.amount)), 0) as effective_cost,
    map_from_entries(list_transform(labels, lambda l: struct_pack(k := l.key, v := l.value))) as tags
from read_parquet('{{ var("bills") }}/gcp.parquet')
