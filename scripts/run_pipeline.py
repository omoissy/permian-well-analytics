#!/usr/bin/env python3
"""Run reservoir analytics (DCA, backtest, parent-child interference, anomalies) on DuckDB marts."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from permian_analytics.anomalies import detect_production_anomalies
from permian_analytics.dashboard_export import export_dashboard_json
from permian_analytics.dca import run_dca_suite
from permian_analytics.interference import analyze_parent_child_interference


def run_analytics_pipeline(db_path: Path, dashboard_out: Path) -> None:
    con = duckdb.connect(str(db_path))
    try:
        wells_df = con.execute("SELECT * FROM main_marts.dim_wells").df()
        prod_df = con.execute("SELECT * FROM main_marts.fct_monthly_production").df()

        print(f"Loaded {len(wells_df)} wells and {len(prod_df)} monthly rows from DuckDB.")

        dca_df, curves_by_api = run_dca_suite(wells_df, prod_df, holdout_months=12, min_post_peak_months=24, n_boot=80)
        now_ts = datetime.now(timezone.utc).replace(tzinfo=None)
        dca_df["_computed_at"] = now_ts

        pairs_df, interference_summary = analyze_parent_child_interference(wells_df)
        pairs_df["_computed_at"] = now_ts

        anomalies_df = detect_production_anomalies(prod_df, dca_df)

        con.register("dca_tmp", dca_df)
        con.execute("CREATE OR REPLACE TABLE raw.decline_forecasts_stage AS SELECT * FROM dca_tmp;")

        con.register("pairs_tmp", pairs_df)
        con.execute("CREATE OR REPLACE TABLE raw.parent_child_pairs_stage AS SELECT * FROM pairs_tmp;")

        con.register("anom_tmp", anomalies_df)
        con.execute("CREATE OR REPLACE TABLE raw.production_anomalies_stage AS SELECT * FROM anom_tmp;")

        payload = export_dashboard_json(
            wells_df=wells_df,
            dca_df=dca_df,
            curves_by_api=curves_by_api,
            pairs_df=pairs_df,
            interference_summary=interference_summary,
            anomalies_df=anomalies_df,
            out_path=dashboard_out,
        )

        print(f"DCA backtested wells: {len(dca_df)}")
        for m in payload["backtest"]["models"]:
            print(
                f"  {m['name']}: median MAPE={m['median_mape']}%, mean MAPE={m['mean_mape']}%, "
                f"median RMSE={m['median_rmse']} bbl/mo, median bias={m['median_bias_pct']}%"
            )
        print(f"Parent-child pairs: {len(pairs_df)} | Buckets: {interference_summary['buckets']}")
        print(f"Mann-Whitney tight vs wide: {interference_summary['mann_whitney_tight_vs_wide']}")
        print(f"Flagged production anomalies: {len(anomalies_df)}")
        print(f"Dashboard JSON written to {dashboard_out}")
    finally:
        con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Permian reservoir analytics pipeline.")
    parser.add_argument("--db", type=Path, default=Path("data/permian.duckdb"))
    parser.add_argument("--out", type=Path, default=Path("docs/data/dashboard.json"))
    args = parser.parse_args()
    run_analytics_pipeline(args.db, args.out)


if __name__ == "__main__":
    main()
