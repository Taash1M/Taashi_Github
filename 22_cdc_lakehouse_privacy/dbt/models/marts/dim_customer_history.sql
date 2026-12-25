-- Type 2 history of the attributes used for territory and segment reporting, built from the change log.
with versions as (
    select
        customer_id, region, segment, _partition, _offset, _op, _committed_at,
        lag(region || '|' || segment) over (partition by customer_id order by _offset) as previous
    from {{ source('log', 'customers') }}
    where _op <> 'delete'
),

changed as (
    select * from versions
    where previous is null or previous <> region || '|' || segment
)

select
    customer_id,
    region,
    segment,
    _offset as version_offset,
    _committed_at as valid_from,
    lead(_committed_at) over (partition by customer_id order by _offset) as valid_to,
    lead(_offset) over (partition by customer_id order by _offset) is null as is_current
from changed
