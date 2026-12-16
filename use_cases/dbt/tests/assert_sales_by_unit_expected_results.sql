{{ config(tags=['verify']) }}
-- Deployment verification: the mart must hold exactly these totals, derived from seeds/raw_sales.csv
-- (ci/validate.py recomputes them from the CSV, so the two cannot drift apart unnoticed).
-- Returns every expected row that is missing or different, and every unexpected row.
with expected as (
    select * from values
        ('Retail',    220, 26400.00),
        ('Wholesale',  90, 67500.00)
        as v (business_unit, total_transactions, total_revenue)
),
actual as (
    select business_unit, total_transactions, total_revenue from {{ ref('sales_by_unit') }}
)
select 'missing or different' as problem, e.business_unit
from expected as e
left join actual as a
    on e.business_unit = a.business_unit
    and e.total_transactions = a.total_transactions
    and e.total_revenue = a.total_revenue
where a.business_unit is null
union all
select 'unexpected', a.business_unit
from actual as a
where a.business_unit not in (select business_unit from expected)
