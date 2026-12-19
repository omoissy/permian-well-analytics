with wells as (
    select * from {{ ref('dim_wells') }}
)

select
    operator_name_norm,
    count(*) as well_count,
    count(distinct county_name) as active_counties,
    string_agg(distinct sub_basin, ', ' order by sub_basin) as sub_basins,
    sum(cum_oil_bbl) as total_cum_oil_bbl,
    sum(cum_gas_mcf) as total_cum_gas_mcf,
    sum(cum_boe) as total_cum_boe,
    avg(cum_12m_oil_bbl) filter (where active_oil_months >= 12) as avg_12m_oil_bbl_per_well,
    avg(peak_monthly_oil_bbl) filter (where active_oil_months >= 1) as avg_peak_monthly_oil_bbl
from wells
group by operator_name_norm
