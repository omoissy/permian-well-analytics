-- Singular test: BOE must equal oil_bbl + gas_mcf / 6.0 within floating-point tolerance.
select
    well_month_id,
    oil_bbl,
    gas_mcf,
    boe
from {{ ref('fct_monthly_production') }}
where abs(boe - (oil_bbl + gas_mcf / 6.0)) > 1e-6
