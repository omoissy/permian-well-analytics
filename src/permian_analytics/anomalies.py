"""Production anomaly & unexpected shut-in detection relative to fitted decline curves."""

from __future__ import annotations

import numpy as np
import pandas as pd

from permian_analytics.dca import (
    DEFAULT_D_MIN_ANNUAL,
    annual_effective_to_monthly_nominal,
    modified_hyperbolic_rate,
)


def detect_production_anomalies(
    prod_df: pd.DataFrame,
    dca_df: pd.DataFrame,
    min_expected_bbl: float = 500.0,
    drop_threshold_pct: float = -45.0,
    z_threshold: float = -2.5,
) -> pd.DataFrame:
    """Flag genuine sudden monthly oil drops relative to each well's Modified Hyperbolic curve.

    Excludes unfiled Texas RRC arrears months (prod_report_filed == False) so filing lag
    is never misclassified as a shut-in.
    """
    if dca_df.empty or prod_df.empty:
        return pd.DataFrame()

    dca_map = dca_df.set_index("api_10").to_dict(orient="index")
    anomalies: list[dict[str, object]] = []

    for api_10, grp in prod_df.groupby("api_10"):
        if api_10 not in dca_map:
            continue
        params = dca_map[api_10]
        g = grp.sort_values("production_month").reset_index(drop=True)
        # Keep only months where operators filed production reports (exclude RRC arrears lag)
        if "prod_report_filed" in g.columns:
            g = g[g["prod_report_filed"].astype(bool)].reset_index(drop=True)
        pos_idx = g.index[g["oil_bbl"] > 0].tolist()
        if len(pos_idx) < 12:
            continue
        first_pos = pos_idx[0]
        search_slice = g.iloc[first_pos : min(len(g), first_pos + 6)]
        peak_row_idx = int(search_slice["oil_bbl"].idxmax())
        g_post = g.iloc[peak_row_idx:].reset_index(drop=True)
        if len(g_post) < 12:
            continue

        t_arr = np.arange(len(g_post), dtype=float)
        actual = g_post["oil_bbl"].to_numpy(dtype=float)
        d_min_m = annual_effective_to_monthly_nominal(
            float(params.get("mod_hyp_d_min_annual", DEFAULT_D_MIN_ANNUAL))
        )
        expected = modified_hyperbolic_rate(
            t_arr,
            float(params["mod_hyp_qi"]),
            float(params["mod_hyp_di_monthly"]),
            float(params["mod_hyp_b"]),
            d_min_m,
        )

        log_resid = np.log1p(actual) - np.log1p(expected)
        med = float(np.median(log_resid))
        mad = float(np.median(np.abs(log_resid - med)))
        scale = max(mad / 0.6745, 0.12)
        z_scores = (log_resid - med) / scale

        for i in range(1, len(g_post) - 1):
            exp_val = float(expected[i])
            act_val = float(actual[i])
            if exp_val < min_expected_bbl:
                continue
            drop_pct = ((act_val - exp_val) / exp_val) * 100.0
            z = float(z_scores[i])
            if drop_pct <= drop_threshold_pct and z <= z_threshold:
                ratio = act_val / exp_val
                next_recovers = float(actual[i + 1]) > 0.65 * float(expected[i + 1])
                if act_val <= 1.0 or ratio < 0.05:
                    event_type = "Full Shut-In"
                elif next_recovers:
                    event_type = "Transient Curtailment / Offset Frac-Hit"
                else:
                    event_type = "Severe Drop / Artificial-Lift Issue"

                anomalies.append(
                    {
                        "api_10": str(api_10),
                        "county_name": str(params["county_name"]),
                        "sub_basin": str(params["sub_basin"]),
                        "operator_name_norm": str(params["operator_name_norm"]),
                        "production_month": pd.Timestamp(g_post["production_month"].iloc[i]).strftime("%Y-%m"),
                        "actual_oil_bbl": round(act_val, 1),
                        "expected_oil_bbl": round(exp_val, 1),
                        "drop_pct": round(drop_pct, 1),
                        "z_score": round(z, 2),
                        "event_type": event_type,
                    }
                )

    df = pd.DataFrame(anomalies)
    if not df.empty:
        df = df.sort_values(["z_score", "expected_oil_bbl"], ascending=[True, False]).reset_index(drop=True)
    return df
