"""Unit tests for production anomaly and shut-in detection."""

from __future__ import annotations

import numpy as np
import pandas as pd

from permian_analytics.anomalies import detect_production_anomalies
from permian_analytics.dca import annual_effective_to_monthly_nominal, modified_hyperbolic_rate


def test_detects_reported_shutin_and_ignores_unfiled_arrears():
    months = pd.date_range("2021-01-01", periods=24, freq="MS")
    t = np.arange(24, dtype=float)
    d_min_m = annual_effective_to_monthly_nominal(0.07)
    oil = modified_hyperbolic_rate(t, qi=20000.0, di=0.15, b=0.9, d_min_monthly=d_min_m)
    oil[10] = 0.0  # genuine reported shut-in
    oil[22] = 0.0  # unfiled arrears month

    filed = [True] * 24
    filed[22] = False
    filed[23] = False

    prod_df = pd.DataFrame(
        {
            "api_10": ["42-329-99999"] * 24,
            "production_month": months,
            "oil_bbl": oil,
            "prod_report_filed": filed,
        }
    )
    dca_df = pd.DataFrame(
        [
            {
                "api_10": "42-329-99999",
                "county_name": "MIDLAND",
                "sub_basin": "Midland Basin",
                "operator_name_norm": "TEST OP",
                "mod_hyp_qi": 20000.0,
                "mod_hyp_di_monthly": 0.15,
                "mod_hyp_b": 0.9,
                "mod_hyp_d_min_annual": 0.07,
            }
        ]
    )

    anomalies = detect_production_anomalies(prod_df, dca_df)
    assert len(anomalies) == 1
    assert anomalies.iloc[0]["production_month"] == "2021-11"
    assert anomalies.iloc[0]["event_type"] == "Full Shut-In"
