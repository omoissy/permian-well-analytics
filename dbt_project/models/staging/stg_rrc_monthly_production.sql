with src as (
    select * from {{ source('rrc_raw', 'rrc_monthly_production') }}
),

wells as (
    select api_10, lease_no, county_name, sub_basin
    from {{ ref('stg_rrc_wells') }}
),

normalized as (
    select
        w.api_10,
        trim(s.lease_no) as lease_no,
        w.county_name,
        w.sub_basin,
        strptime(trim(s.cycle_year_month) || '01', '%Y%m%d')::date as production_month,
        cast(s.cycle_year as integer) as cycle_year,
        cast(s.cycle_month as integer) as cycle_month,
        trim(s.operator_no) as operator_no,
        trim(coalesce(s.operator_name, 'UNKNOWN')) as operator_name_raw,
        trim(
            regexp_replace(
                regexp_replace(
                    regexp_replace(
                        upper(trim(coalesce(s.operator_name, 'UNKNOWN'))),
                        '[,\.]+',
                        ' ',
                        'g'
                    ),
                    '\s+(LLC|L\s*L\s*C|INC|LP|L\s*P|CORP|CORPORATION|CO|COMPANY|OPERATING|RESOURCES|ENERGY|PRODUCTION|DEVELOPMENT|PERMIAN)+\s*$',
                    '',
                    'g'
                ),
                '\s+',
                ' ',
                'g'
            )
        ) as operator_name_norm,
        trim(coalesce(s.field_no, '')) as field_no,
        trim(coalesce(s.field_name, 'UNKNOWN')) as field_name,
        trim(coalesce(s.lease_name, 'UNKNOWN')) as lease_name,
        upper(trim(coalesce(s.prod_report_filed_flag, 'N'))) = 'Y' as prod_report_filed,
        greatest(coalesce(cast(s.lease_oil_prod_vol as double), 0.0), 0.0)
            + greatest(coalesce(cast(s.lease_cond_prod_vol as double), 0.0), 0.0) as oil_bbl,
        greatest(coalesce(cast(s.lease_csgd_prod_vol as double), 0.0), 0.0)
            + greatest(coalesce(cast(s.lease_gas_prod_vol as double), 0.0), 0.0) as gas_mcf,
        s._loaded_at
    from src s
    inner join wells w on trim(s.lease_no) = w.lease_no
),

deduped as (
    select
        *,
        row_number() over (
            partition by api_10, production_month
            order by prod_report_filed desc, oil_bbl desc
        ) as _rn
    from normalized
)

select
    api_10 || '_' || strftime(production_month, '%Y%m') as well_month_id,
    api_10,
    lease_no,
    county_name,
    sub_basin,
    production_month,
    cycle_year,
    cycle_month,
    operator_no,
    operator_name_raw,
    case when length(operator_name_norm) < 2 then operator_name_raw else operator_name_norm end as operator_name_norm,
    field_no,
    field_name,
    lease_name,
    prod_report_filed,
    oil_bbl,
    gas_mcf,
    oil_bbl + (gas_mcf / 6.0) as boe,
    case when oil_bbl > 0 then (gas_mcf * 1000.0) / oil_bbl else null end as gor_scf_per_bbl,
    (oil_bbl = 0 and gas_mcf = 0) as is_zero_production_month,
    _loaded_at
from deduped
where _rn = 1
