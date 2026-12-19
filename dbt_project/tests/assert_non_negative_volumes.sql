-- Singular test: oil, gas, and BOE volumes must never be negative.
select
    well_month_id,
    api_10,
    production_month,
    oil_bbl,
    gas_mcf,
    boe
from {{ ref('fct_monthly_production') }}
where oil_bbl < 0 or gas_mcf < 0 or boe < 0
