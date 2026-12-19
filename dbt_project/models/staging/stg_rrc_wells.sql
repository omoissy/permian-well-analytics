with src as (
    select * from {{ source('rrc_raw', 'rrc_wells') }}
),

lease_oil as (
    select
        trim(lease_no) as lease_no,
        sum(coalesce(cast(lease_oil_prod_vol as double), 0.0)) as total_lease_oil
    from {{ source('rrc_raw', 'rrc_monthly_production') }}
    group by 1
),

cleaned as (
    select
        trim(s.api_10) as api_10,
        trim(s.api_10) || '-0000' as api_14,
        lpad(trim(s.api_8), 8, '0') as api_8,
        lpad(trim(s.api_county_code), 3, '0') as api_county_code,
        lpad(trim(s.api_unique_no), 5, '0') as api_unique_no,
        trim(s.district_no) as district_no,
        trim(s.district_name) as district_name,
        trim(s.lease_no) as lease_no,
        trim(s.well_no) as well_no,
        upper(trim(s.oil_gas_code)) as oil_gas_code,
        upper(trim(s.county_name)) as county_name,
        case
            when upper(trim(s.county_name)) in ('MIDLAND', 'MARTIN', 'UPTON', 'HOWARD', 'GLASSCOCK', 'ECTOR', 'REAGAN') then 'Midland Basin'
            when upper(trim(s.county_name)) in ('REEVES', 'LOVING', 'WARD', 'PECOS', 'CULBERSON', 'WINKLER') then 'Delaware Basin'
            else 'Permian Other'
        end as sub_basin,
        cast(s.latitude_nad83 as double) as latitude_nad83,
        cast(s.longitude_nad83 as double) as longitude_nad83,
        trim(coalesce(s.gis_symbol_description, 'Unknown')) as gis_symbol_description,
        case
            when trim(coalesce(s.wellbore_shutin_dt, '000000')) ~ '^[12][0-9]{5}$'
                then strptime(trim(s.wellbore_shutin_dt) || '01', '%Y%m%d')::date
            else null
        end as wellbore_shutin_date,
        upper(trim(coalesce(s.well_14b2_status_code, 'N'))) = 'Y' as is_14b2_inactive,
        regexp_matches(upper(trim(coalesce(s.well_no, ''))), 'H') as is_horizontal,
        s._loaded_at,
        row_number() over (
            partition by trim(s.api_10)
            order by coalesce(lo.total_lease_oil, 0.0) desc, trim(s.lease_no) desc
        ) as _api_rn
    from src s
    left join lease_oil lo on trim(s.lease_no) = lo.lease_no
)

select
    api_10,
    api_14,
    api_8,
    api_county_code,
    api_unique_no,
    district_no,
    district_name,
    lease_no,
    well_no,
    oil_gas_code,
    county_name,
    sub_basin,
    latitude_nad83,
    longitude_nad83,
    gis_symbol_description,
    wellbore_shutin_date,
    is_14b2_inactive,
    is_horizontal,
    _loaded_at
from cleaned
where _api_rn = 1
