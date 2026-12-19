with wells as (
    select * from {{ ref('dim_wells') }}
),

prod as (
    select * from {{ ref('fct_monthly_production') }}
),

early_perf as (
    select
        api_10,
        sum(oil_bbl) filter (where months_since_first_oil between 0 and 2) as ip90_oil_bbl,
        sum(oil_bbl) filter (where months_since_first_oil between 0 and 5) as ip180_oil_bbl,
        sum(oil_bbl) filter (where months_since_first_oil between 0 and 11) as ip365_oil_bbl,
        sum(boe) filter (where months_since_first_oil between 0 and 11) as ip365_boe,
        max(oil_bbl) filter (where months_since_first_oil between 0 and 5) as peak_early_month_oil_bbl
    from prod
    group by api_10
)

select
    w.api_10,
    w.lease_no,
    w.county_name,
    w.sub_basin,
    w.operator_name_norm,
    w.field_name,
    w.is_horizontal,
    w.first_oil_month,
    w.wellbore_shutin_date,
    w.active_oil_months,
    coalesce(e.peak_early_month_oil_bbl, 0.0) as peak_early_month_oil_bbl,
    coalesce(e.ip90_oil_bbl, 0.0) as ip90_oil_bbl,
    coalesce(e.ip180_oil_bbl, 0.0) as ip180_oil_bbl,
    coalesce(e.ip365_oil_bbl, 0.0) as ip365_oil_bbl,
    coalesce(e.ip365_boe, 0.0) as ip365_boe
from wells w
left join early_perf e on w.api_10 = e.api_10
