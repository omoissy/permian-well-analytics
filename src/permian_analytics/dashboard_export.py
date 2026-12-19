"""Build compact verified JSON payload for the phone-friendly GitHub Pages dashboard."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd


def export_dashboard_json(
    wells_df: pd.DataFrame,
    dca_df: pd.DataFrame,
    curves_by_api: dict[str, list[dict[str, Any]]],
    pairs_df: pd.DataFrame,
    interference_summary: dict[str, Any],
    anomalies_df: pd.DataFrame,
    out_path: Path,
) -> dict[str, Any]:
    """Assemble and write docs/data/dashboard.json from real DuckDB + analytics results."""
    backtest_summary = {
        "wells_evaluated": int(len(dca_df)),
        "holdout_months": int(dca_df["holdout_months"].iloc[0]) if not dca_df.empty else 12,
        "models": [
            {
                "name": "Modified Hyperbolic (7% Dmin)",
                "key": "mod_hyp",
                "median_mape": round(float(dca_df["mod_hyp_mape"].median()), 2),
                "mean_mape": round(float(dca_df["mod_hyp_mape"].mean()), 2),
                "median_rmse": round(float(dca_df["mod_hyp_rmse"].median()), 1),
                "median_bias_pct": round(float(dca_df["mod_hyp_bias_pct"].median()), 2),
            },
            {
                "name": "Arps Hyperbolic",
                "key": "arps",
                "median_mape": round(float(dca_df["arps_mape"].median()), 2),
                "mean_mape": round(float(dca_df["arps_mape"].mean()), 2),
                "median_rmse": round(float(dca_df["arps_rmse"].median()), 1),
                "median_bias_pct": round(float(dca_df["arps_bias_pct"].median()), 2),
            },
            {
                "name": "Exponential Baseline",
                "key": "exp",
                "median_mape": round(float(dca_df["exp_mape"].median()), 2),
                "mean_mape": round(float(dca_df["exp_mape"].mean()), 2),
                "median_rmse": round(float(dca_df["exp_rmse"].median()), 1),
                "median_bias_pct": round(float(dca_df["exp_bias_pct"].median()), 2),
            },
        ]
        if not dca_df.empty
        else [],
    }

    dca_merged = dca_df.merge(
        wells_df[["api_10", "lease_name", "well_no", "field_name", "latitude_nad83", "longitude_nad83", "first_oil_month"]],
        on="api_10",
        how="left",
    ).sort_values(["cum_oil_to_date_bbl"], ascending=False)

    featured_wells = []
    for _, row in dca_merged.head(48).iterrows():
        api = str(row["api_10"])
        if api not in curves_by_api:
            continue
        featured_wells.append(
            {
                "api_10": api,
                "lease_name": str(row["lease_name"]),
                "well_no": str(row["well_no"]),
                "county": str(row["county_name"]),
                "sub_basin": str(row["sub_basin"]),
                "operator": str(row["operator_name_norm"]),
                "field": str(row["field_name"]),
                "lat": round(float(row["latitude_nad83"]), 5),
                "lon": round(float(row["longitude_nad83"]), 5),
                "first_oil": str(row["first_oil_month"])[:7],
                "active_months": int(row["active_oil_months"]),
                "cum_oil_bbl": round(float(row["cum_oil_to_date_bbl"]), 0),
                "qi": float(row["mod_hyp_qi"]),
                "di": float(row["mod_hyp_di_monthly"]),
                "b": float(row["mod_hyp_b"]),
                "eur_p10": round(float(row["eur_30yr_p10_bbl"]), 0),
                "eur_p50": round(float(row["eur_30yr_p50_bbl"]), 0),
                "eur_p90": round(float(row["eur_30yr_p90_bbl"]), 0),
                "mod_hyp_mape": float(row["mod_hyp_mape"]),
                "arps_mape": float(row["arps_mape"]),
                "exp_mape": float(row["exp_mape"]),
                "series": curves_by_api[api],
            }
        )

    county_breakdown = []
    for county, grp in wells_df.groupby("county_name"):
        county_breakdown.append(
            {
                "county": str(county),
                "sub_basin": str(grp["sub_basin"].iloc[0]),
                "wells": int(len(grp)),
                "cum_oil_mmbbl": round(float(grp["cum_oil_bbl"].sum()) / 1e6, 2),
                "cum_boe_mmboe": round(float(grp["cum_boe"].sum()) / 1e6, 2),
                "median_12m_oil_bbl": round(float(grp[grp["active_oil_months"] >= 12]["cum_12m_oil_bbl"].median()), 0),
            }
        )

    payload: dict[str, Any] = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "Texas Railroad Commission District 08 PDQ + Public GIS (NAD83)",
        "kpis": {
            "total_wells": int(len(wells_df)),
            "backtested_wells": int(len(dca_df)),
            "parent_child_pairs": int(len(pairs_df)),
            "flagged_anomalies": int(len(anomalies_df)),
            "total_cum_oil_mmbbl": round(float(wells_df["cum_oil_bbl"].sum()) / 1e6, 2),
            "total_cum_boe_mmboe": round(float(wells_df["cum_boe"].sum()) / 1e6, 2),
            "median_eur_p50_kbbl": round(float(dca_df["eur_30yr_p50_bbl"].median()) / 1e3, 1) if not dca_df.empty else 0.0,
        },
        "counties": county_breakdown,
        "backtest": backtest_summary,
        "interference": interference_summary,
        "anomalies": anomalies_df.head(30).to_dict(orient="records") if not anomalies_df.empty else [],
        "wells": featured_wells,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, separators=(",", ":")) + "\n", encoding="utf-8")
    return payload
