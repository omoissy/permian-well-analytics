#!/usr/bin/env python3
"""Load raw Texas RRC Permian Basin CSVs into DuckDB raw schema (idempotent)."""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb


def load_raw_tables(data_dir: Path, db_path: Path) -> dict[str, int]:
    wells_csv = data_dir / "rrc_permian_wells.csv"
    prod_csv = data_dir / "rrc_permian_monthly_production.csv"
    if not wells_csv.exists() or not prod_csv.exists():
        raise FileNotFoundError(f"Expected RRC CSVs in {data_dir}")

    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS raw;")
        con.execute(
            f"""
            CREATE OR REPLACE TABLE raw.rrc_wells AS
            SELECT
                *,
                CURRENT_TIMESTAMP AS _loaded_at
            FROM read_csv_auto('{wells_csv.as_posix()}', header=true, all_varchar=false, types={{
                'api_10': 'VARCHAR',
                'api_8': 'VARCHAR',
                'api_county_code': 'VARCHAR',
                'api_unique_no': 'VARCHAR',
                'district_no': 'VARCHAR',
                'district_name': 'VARCHAR',
                'lease_no': 'VARCHAR',
                'well_no': 'VARCHAR',
                'oil_gas_code': 'VARCHAR',
                'county_name': 'VARCHAR',
                'wellbore_shutin_dt': 'VARCHAR',
                'well_14b2_status_code': 'VARCHAR'
            }});
            """
        )
        con.execute(
            f"""
            CREATE OR REPLACE TABLE raw.rrc_monthly_production AS
            SELECT
                *,
                CURRENT_TIMESTAMP AS _loaded_at
            FROM read_csv_auto('{prod_csv.as_posix()}', header=true, all_varchar=false, types={{
                'oil_gas_code': 'VARCHAR',
                'district_no': 'VARCHAR',
                'lease_no': 'VARCHAR',
                'cycle_year': 'VARCHAR',
                'cycle_month': 'VARCHAR',
                'cycle_year_month': 'VARCHAR',
                'operator_no': 'VARCHAR',
                'operator_name': 'VARCHAR',
                'field_no': 'VARCHAR',
                'field_name': 'VARCHAR',
                'lease_name': 'VARCHAR',
                'prod_report_filed_flag': 'VARCHAR'
            }});
            """
        )

        # Ensure analytics staging tables exist so dbt can validate schemas on first pass
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS raw.decline_forecasts_stage (
                api_10 VARCHAR,
                lease_no VARCHAR,
                county_name VARCHAR,
                sub_basin VARCHAR,
                operator_name_norm VARCHAR,
                active_oil_months INTEGER,
                fit_months INTEGER,
                holdout_months INTEGER,
                mod_hyp_qi DOUBLE,
                mod_hyp_di_monthly DOUBLE,
                mod_hyp_b DOUBLE,
                mod_hyp_d_min_annual DOUBLE,
                arps_qi DOUBLE,
                arps_di_monthly DOUBLE,
                arps_b DOUBLE,
                exp_qi DOUBLE,
                exp_di_monthly DOUBLE,
                mod_hyp_mape DOUBLE,
                arps_mape DOUBLE,
                exp_mape DOUBLE,
                mod_hyp_rmse DOUBLE,
                arps_rmse DOUBLE,
                exp_rmse DOUBLE,
                mod_hyp_bias_pct DOUBLE,
                arps_bias_pct DOUBLE,
                exp_bias_pct DOUBLE,
                eur_30yr_p10_bbl DOUBLE,
                eur_30yr_p50_bbl DOUBLE,
                eur_30yr_p90_bbl DOUBLE,
                cum_oil_to_date_bbl DOUBLE,
                _computed_at TIMESTAMP
            );
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS raw.parent_child_pairs_stage (
                pair_id VARCHAR,
                child_api_10 VARCHAR,
                parent_api_10 VARCHAR,
                county_name VARCHAR,
                sub_basin VARCHAR,
                child_operator VARCHAR,
                parent_operator VARCHAR,
                distance_ft DOUBLE,
                spacing_bucket VARCHAR,
                months_between_first_oil INTEGER,
                child_cum12_oil_bbl DOUBLE,
                parent_cum12_oil_bbl DOUBLE,
                child_cum12_boe DOUBLE,
                parent_cum12_boe DOUBLE,
                oil_ratio_child_to_parent DOUBLE,
                boe_ratio_child_to_parent DOUBLE,
                _computed_at TIMESTAMP
            );
            """
        )

        w_cnt = con.execute("SELECT COUNT(*) FROM raw.rrc_wells").fetchone()[0]
        p_cnt = con.execute("SELECT COUNT(*) FROM raw.rrc_monthly_production").fetchone()[0]
        return {"rrc_wells": w_cnt, "rrc_monthly_production": p_cnt}
    finally:
        con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Load raw RRC Permian CSVs into DuckDB.")
    parser.add_argument("--data-dir", type=Path, default=Path("data/sample"))
    parser.add_argument("--db", type=Path, default=Path("data/permian.duckdb"))
    args = parser.parse_args()
    counts = load_raw_tables(args.data_dir, args.db)
    print(f"Loaded DuckDB ({args.db}): {counts}")


if __name__ == "__main__":
    main()
