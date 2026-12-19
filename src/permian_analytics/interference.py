"""Parent-child well spacing interference analysis using NAD83 Haversine distances."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu

EARTH_RADIUS_FT = 20_902_231.0

SPACING_BUCKETS = ["<660 ft", "660-1320 ft", "1320-2640 ft", ">2640 ft"]


def haversine_ft(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle surface distance in feet between two WGS84/NAD83 points."""
    phi1, phi2 = np.radians(lat1), np.radians(lat2)
    dphi = np.radians(lat2 - lat1)
    dlam = np.radians(lon2 - lon1)
    a = np.sin(dphi / 2.0) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(dlam / 2.0) ** 2
    return float(2.0 * EARTH_RADIUS_FT * np.arcsin(np.sqrt(min(1.0, max(0.0, a)))))


def assign_spacing_bucket(distance_ft: float) -> str:
    if distance_ft < 660.0:
        return "<660 ft"
    if distance_ft < 1320.0:
        return "660-1320 ft"
    if distance_ft < 2640.0:
        return "1320-2640 ft"
    return ">2640 ft"


def bootstrap_median_ci(
    values: np.ndarray,
    n_boot: int = 1000,
    seed: int = 42,
) -> tuple[float, float]:
    """95% percentile bootstrap confidence interval for the median."""
    if len(values) == 0:
        return float("nan"), float("nan")
    if len(values) == 1:
        v = float(values[0])
        return v, v
    rng = np.random.default_rng(seed)
    medians = np.empty(n_boot, dtype=float)
    n = len(values)
    for i in range(n_boot):
        sample = values[rng.integers(0, n, size=n)]
        medians[i] = float(np.median(sample))
    return float(np.percentile(medians, 2.5)), float(np.percentile(medians, 97.5))


def analyze_parent_child_interference(
    wells_df: pd.DataFrame,
    min_timing_offset_months: int = 3,
    min_active_months: int = 12,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Pair each child well with its nearest earlier-producing parent well in the same sub-basin."""
    eligible = wells_df.copy()
    eligible = eligible[
        (eligible["active_oil_months"] >= min_active_months)
        & eligible["first_oil_month"].notna()
        & (eligible["cum_12m_oil_bbl"] > 0)
    ].copy()
    eligible["first_oil_ts"] = pd.to_datetime(eligible["first_oil_month"])
    eligible = eligible.reset_index(drop=True)

    pairs: list[dict[str, Any]] = []
    for i, child in eligible.iterrows():
        c_ts = child["first_oil_ts"]
        c_lat = float(child["latitude_nad83"])
        c_lon = float(child["longitude_nad83"])
        c_basin = str(child["sub_basin"])

        best_parent = None
        best_dist = float("inf")
        best_months = 0

        for j, cand in eligible.iterrows():
            if i == j or str(cand["sub_basin"]) != c_basin:
                continue
            p_ts = cand["first_oil_ts"]
            months_diff = (c_ts.year - p_ts.year) * 12 + (c_ts.month - p_ts.month)
            if months_diff < min_timing_offset_months:
                continue
            dist = haversine_ft(c_lat, c_lon, float(cand["latitude_nad83"]), float(cand["longitude_nad83"]))
            if dist < best_dist:
                best_dist = dist
                best_parent = cand
                best_months = int(months_diff)

        if best_parent is None:
            continue

        c_oil = float(child["cum_12m_oil_bbl"])
        p_oil = float(best_parent["cum_12m_oil_bbl"])
        c_boe = float(child["cum_12m_boe"])
        p_boe = float(best_parent["cum_12m_boe"])

        pairs.append(
            {
                "pair_id": f"{child['api_10']}__{best_parent['api_10']}",
                "child_api_10": str(child["api_10"]),
                "parent_api_10": str(best_parent["api_10"]),
                "county_name": str(child["county_name"]),
                "sub_basin": c_basin,
                "child_operator": str(child["operator_name_norm"]),
                "parent_operator": str(best_parent["operator_name_norm"]),
                "distance_ft": round(best_dist, 1),
                "spacing_bucket": assign_spacing_bucket(best_dist),
                "months_between_first_oil": best_months,
                "child_cum12_oil_bbl": round(c_oil, 1),
                "parent_cum12_oil_bbl": round(p_oil, 1),
                "child_cum12_boe": round(c_boe, 1),
                "parent_cum12_boe": round(p_boe, 1),
                "oil_ratio_child_to_parent": round(c_oil / p_oil, 4) if p_oil > 0 else np.nan,
                "boe_ratio_child_to_parent": round(c_boe / p_boe, 4) if p_boe > 0 else np.nan,
            }
        )

    pairs_df = pd.DataFrame(pairs)
    bucket_stats: list[dict[str, Any]] = []
    for bucket in SPACING_BUCKETS:
        sub = pairs_df[pairs_df["spacing_bucket"] == bucket] if not pairs_df.empty else pd.DataFrame()
        if sub.empty:
            bucket_stats.append(
                {
                    "bucket": bucket,
                    "pair_count": 0,
                    "median_child_12m_oil_bbl": None,
                    "median_parent_12m_oil_bbl": None,
                    "median_oil_ratio": None,
                    "ci95_low": None,
                    "ci95_high": None,
                }
            )
            continue
        ratios = sub["oil_ratio_child_to_parent"].dropna().to_numpy(dtype=float)
        ci_lo, ci_hi = bootstrap_median_ci(ratios, n_boot=1000, seed=42)
        bucket_stats.append(
            {
                "bucket": bucket,
                "pair_count": int(len(sub)),
                "median_child_12m_oil_bbl": round(float(sub["child_cum12_oil_bbl"].median()), 1),
                "median_parent_12m_oil_bbl": round(float(sub["parent_cum12_oil_bbl"].median()), 1),
                "median_oil_ratio": round(float(np.median(ratios)), 3),
                "ci95_low": round(ci_lo, 3),
                "ci95_high": round(ci_hi, 3),
            }
        )

    mw_summary: dict[str, Any] = {"tested": False}
    if not pairs_df.empty:
        tight = pairs_df[pairs_df["distance_ft"] < 1320.0]["oil_ratio_child_to_parent"].dropna().to_numpy()
        wide = pairs_df[pairs_df["distance_ft"] >= 1320.0]["oil_ratio_child_to_parent"].dropna().to_numpy()
        if len(tight) >= 3 and len(wide) >= 3:
            stat, pval = mannwhitneyu(tight, wide, alternative="two-sided")
            mw_summary = {
                "tested": True,
                "tight_n": int(len(tight)),
                "wide_n": int(len(wide)),
                "tight_median_ratio": round(float(np.median(tight)), 3),
                "wide_median_ratio": round(float(np.median(wide)), 3),
                "u_statistic": round(float(stat), 2),
                "p_value": round(float(pval), 4),
            }

    return pairs_df, {"buckets": bucket_stats, "mann_whitney_tight_vs_wide": mw_summary}
