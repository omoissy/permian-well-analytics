with prod as (
    select * from {{ ref('stg_rrc_monthly_production') }}
),

first_oil as (
    select
        api_10,
        min(production_month) as first_oil_month
    from prod
    where oil_bbl > 0
    group by api_10
)

select
    p.well_month_id,
    p.api_10,
    p.lease_no,
    p.county_name,
    p.sub_basin,
    p.production_month,
    p.cycle_year,
    p.cycle_month,
    f.first_oil_month,
    case
        when f.first_oil_month is not null
            then datediff('month', f.first_oil_month, p.production_month)
        else null
    end as months_since_first_oil,
    p.operator_no,
    p.operator_name_raw,
    p.operator_name_norm,
    p.field_name,
    p.lease_name,
    p.prod_report_filed,
    p.oil_bbl,
    p.gas_mcf,
    p.boe,
    p.gor_scf_per_bbl,
    p.is_zero_production_month
from prod p
left join first_oil f on p.api_10 = f.api_10
