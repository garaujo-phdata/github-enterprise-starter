select
    reporting_period::date as reporting_period,
    trim(business_unit) as business_unit,
    transactions::number(10, 0) as transactions,
    revenue::number(12, 2) as revenue
from {{ ref('raw_sales') }}
