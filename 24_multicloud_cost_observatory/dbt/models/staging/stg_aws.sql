-- A Savings Plan day has three kinds of line: covered use at full price, a negation that takes it off,
-- and the daily fee. Billed cost is the fee. Effective cost spreads the fee over the use it paid for,
-- and leaves the unused part on the fee line, so both columns add up to the same bill.
select
    'AWS' as service_provider_name,
    'aws' as cloud,
    bill_payer_account_id as billing_account_id,
    line_item_usage_account_id as sub_account_id,
    cast(line_item_usage_start_date at time zone 'UTC' as date) as charge_date,
    line_item_product_code as service_name,
    line_item_resource_id as resource_id,
    line_item_currency_code as billing_currency,
    case line_item_line_item_type when 'SavingsPlanRecurringFee' then 'Purchase' else 'Usage' end as charge_category,
    case line_item_line_item_type when 'SavingsPlanCoveredUsage' then 0 else line_item_unblended_cost end as billed_cost,
    case line_item_line_item_type
        when 'SavingsPlanCoveredUsage' then savings_plan_savings_plan_effective_cost
        when 'SavingsPlanRecurringFee' then savings_plan_total_commitment_to_date - savings_plan_used_commitment
        else line_item_unblended_cost
    end as effective_cost,
    resource_tags as tags
from read_parquet('{{ var("bills") }}/aws.parquet')
where line_item_line_item_type <> 'SavingsPlanNegation'
