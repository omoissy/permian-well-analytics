with wells as (
    select * from {{ ref('stg_rrc_wells') }}
),

prod as (
    select * from {{ ref('fct_monthly_production') }}
),

latest_meta as (
    select
        api_10,
        operator_name_norm,
        operator_name_raw,
        field_name,
        lease_name,
        row_number() over (partition by api_10 order by production_month desc) as rn
    from prod
),

agg as (
    select
        api_10,
        min(case when oil_bbl > 0 then production_month end) as first_oil_month,
        max(case when oil_bbl > 0 then production_month end) as last_oil_month,
        count(*) as total_reported_months,
        count(*) filter (where oil_bbl > 0) as active_oil_months,
        max(oil_bbl) as peak_monthly_oil_bbl,
        max(boe) as peak_monthly_boe,
        sum(oil_bbl) as cum_oil_bbl,
        sum(gas_mcf) as cum_gas_mcf,
        sum(boe) as cum_boe,
        sum(oil_bbl) filter (where months_since_first_oil between 0 and 11) as cum_12m_oil_bbl,
        sum(boe) filter (where months_since_first_oil between 0 and 11) as cum_12m_boe,
        avg(gor_scf_per_bbl) filter (where oil_bbl > 100) as avg_gor_scf_per_bbl
    from prod
    group by api_10
)

select
    w.api_10,
    w.api_14,
    w.lease_no,
    w.well_no,
    w.county_name,
    w.sub_basin,
    w.district_name,
    coalesce(m.operator_name_norm, 'UNKNOWN') as operator_name_norm,
    coalesce(m.operator_name_raw, 'UNKNOWN') as operator_name_raw,
    coalesce(m.field_name, 'UNKNOWN') as field_name,
    coalesce(m.lease_name, 'UNKNOWN') as lease_name,
    w.latitude_nad83,
    w.longitude_nad83,
    w.is_horizontal,
    w.is_14b2_inactive,
    w.wellbore_shutin_date,
    a.first_oil_month,
    a.last_oil_month,
    coalesce(a.total_reported_months, 0) as total_reported_months,
    coalesce(a.active_oil_months, 0) as active_oil_months,
    coalesce(a.peak_monthly_oil_bbl, 0.0) as peak_monthly_oil_bbl,
    coalesce(a.peak_monthly_boe, 0.0) as peak_monthly_boe,
    coalesce(a.cum_oil_bbl, 0.0) as cum_oil_bbl,
    coalesce(a.cum_gas_mcf, 0.0) as cum_gas_mcf,
    coalesce(a.cum_boe, 0.0) as cum_boe,
    coalesce(a.cum_12m_oil_bbl, 0.0) as cum_12m_oil_bbl,
    coalesce(a.cum_12m_boe, 0.0) as cum_12m_boe,
    a.avg_gor_scf_per_bbl
from wells w
left join latest_meta m on w.api_10 = m.api_10 and m.rn = 1
left join agg a on w.api_10 = a.api_10
