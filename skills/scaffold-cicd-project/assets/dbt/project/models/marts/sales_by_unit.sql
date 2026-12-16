select
    business_unit,
    sum(transactions) as total_transactions,
    sum(revenue) as total_revenue
from {{ ref('stg_sales') }}
group by business_unit
