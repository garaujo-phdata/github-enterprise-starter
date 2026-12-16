-- Returns the rows that break the rule; the test passes when none are returned.
select reporting_period, business_unit, count(*) as row_count
from {{ ref('stg_sales') }}
group by reporting_period, business_unit
having count(*) > 1
