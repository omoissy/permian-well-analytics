"""Decline Curve Analysis (DCA), out-of-sample backtesting, and bootstrap EUR."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

# Standard Permian terminal exponential decline: 7% effective annual
DEFAULT_D_MIN_ANNUAL = 0.07


def annual_effective_to_monthly_nominal(d_eff_annual: float) -> float:
    """Convert annual effective decline rate (e.g. 0.07) to monthly nominal rate."""
    if not (0.0 < d_eff_annual < 1.0):
        raise ValueError("d_eff_annual must be in (0, 1)")
    return float(-np.log(1.0 - d_eff_annual) / 12.0)


def arps_hyperbolic_rate(t: np.ndarray, qi: float, di: float, b: float) -> np.ndarray:
    """Arps hyperbolic decline rate q(t) = qi / (1 + b * di * t)^(1/b)."""
    t_arr = np.asarray(t, dtype=float)
    b_safe = max(float(b), 1e-4)
    return qi / np.power(1.0 + b_safe * di * t_arr, 1.0 / b_safe)


def exponential_rate(t: np.ndarray, qi: float, di: float) -> np.ndarray:
    """Exponential decline rate q(t) = qi * exp(-di * t)."""
    t_arr = np.asarray(t, dtype=float)
    return qi * np.exp(-di * t_arr)


def modified_hyperbolic_rate(
    t: np.ndarray,
    qi: float,
    di: float,
    b: float,
    d_min_monthly: float,
) -> np.ndarray:
    """Modified hyperbolic decline switching to exponential when D(t) <= d_min_monthly."""
    t_arr = np.asarray(t, dtype=float)
    b_safe = max(float(b), 1e-4)
    if di <= d_min_monthly:
        return qi * np.exp(-di * t_arr)

    t_switch = (di / d_min_monthly - 1.0) / (b_safe * di)
    q_switch = qi / np.power(1.0 + b_safe * di * t_switch, 1.0 / b_safe)

    hyp = qi / np.power(1.0 + b_safe * di * np.minimum(t_arr, t_switch), 1.0 / b_safe)
    exp_part = q_switch * np.exp(-d_min_monthly * np.maximum(t_arr - t_switch, 0.0))
    return np.where(t_arr <= t_switch, hyp, exp_part)


def fit_exponential(t: np.ndarray, q: np.ndarray) -> tuple[float, float]:
    """Fit exponential decline with physical bounds using robust least squares."""
    q_max = float(np.max(q))
    p0 = [max(q[0], 0.5 * q_max), 0.06]
    bounds = ([0.15 * q_max, 1e-4], [3.0 * q_max, 1.5])

    def residuals(params: np.ndarray) -> np.ndarray:
        pred = exponential_rate(t, params[0], params[1])
        return np.log1p(pred) - np.log1p(q)

    res = least_squares(residuals, p0, bounds=bounds, loss="soft_l1", f_scale=0.15, max_nfev=400)
    return float(res.x[0]), float(res.x[1])


def fit_arps_hyperbolic(t: np.ndarray, q: np.ndarray) -> tuple[float, float, float]:
    """Fit Arps hyperbolic decline with physical Permian bounds (0.05 <= b <= 1.5)."""
    q_max = float(np.max(q))
    p0 = [max(q[0], 0.5 * q_max), 0.18, 0.9]
    bounds = ([0.15 * q_max, 1e-4, 0.05], [3.0 * q_max, 2.0, 1.5])

    def residuals(params: np.ndarray) -> np.ndarray:
        pred = arps_hyperbolic_rate(t, params[0], params[1], params[2])
        return np.log1p(pred) - np.log1p(q)

    res = least_squares(residuals, p0, bounds=bounds, loss="soft_l1", f_scale=0.15, max_nfev=500)
    return float(res.x[0]), float(res.x[1]), float(res.x[2])


def fit_modified_hyperbolic(
    t: np.ndarray,
    q: np.ndarray,
    d_min_annual: float = DEFAULT_D_MIN_ANNUAL,
) -> tuple[float, float, float, float]:
    """Fit Modified Hyperbolic decline switching to terminal exponential at d_min_annual."""
    d_min_m = annual_effective_to_monthly_nominal(d_min_annual)
    q_max = float(np.max(q))
    p0 = [max(q[0], 0.5 * q_max), 0.22, 1.0]
    bounds = ([0.15 * q_max, 1e-4, 0.05], [3.0 * q_max, 2.0, 1.5])

    def residuals(params: np.ndarray) -> np.ndarray:
        pred = modified_hyperbolic_rate(t, params[0], params[1], params[2], d_min_m)
        return np.log1p(pred) - np.log1p(q)

    res = least_squares(residuals, p0, bounds=bounds, loss="soft_l1", f_scale=0.15, max_nfev=500)
    return float(res.x[0]), float(res.x[1]), float(res.x[2]), d_min_annual


def compute_error_metrics(actual: np.ndarray, pred: np.ndarray) -> tuple[float, float, float]:
    """Compute MAPE (%), RMSE (bbl/mo), and Bias (%) on positive production months."""
    mask = actual >= 100.0
    if not np.any(mask):
        mask = actual > 0.0
    if not np.any(mask):
        return float("nan"), float("nan"), float("nan")
    a = actual[mask]
    p = pred[mask]
    mape = float(np.mean(np.abs((a - p) / a)) * 100.0)
    rmse = float(np.sqrt(np.mean((p - a) ** 2)))
    bias_pct = float(((np.sum(p) - np.sum(a)) / np.sum(a)) * 100.0)
    return mape, rmse, bias_pct


def bootstrap_eur_p10_p50_p90(
    t_post: np.ndarray,
    q_post: np.ndarray,
    cum_pre_peak: float,
    qi: float,
    di: float,
    b: float,
    d_min_annual: float = DEFAULT_D_MIN_ANNUAL,
    horizon_months: int = 360,
    n_boot: int = 80,
    seed: int = 42,
) -> tuple[float, float, float]:
    """Block/residual bootstrap in log-rate space for 30-year EUR (SPE-PRMS: P90 < P50 < P10)."""
    rng = np.random.default_rng(seed)
    d_min_m = annual_effective_to_monthly_nominal(d_min_annual)
    pred_obs = modified_hyperbolic_rate(t_post, qi, di, b, d_min_m)
    log_res = np.log1p(q_post) - np.log1p(pred_obs)

    t_full = np.arange(0, horizon_months, dtype=float)
    cum_actual_post = float(np.sum(q_post))
    max_obs_t = int(np.max(t_post))
    t_future = t_full[t_full > max_obs_t]

    eurs: list[float] = []
    block_len = min(3, max(1, len(log_res) // 6))
    n_obs = len(log_res)

    for _ in range(n_boot):
        sampled = []
        while len(sampled) < n_obs:
            start = int(rng.integers(0, n_obs))
            for k in range(block_len):
                sampled.append(log_res[(start + k) % n_obs])
        res_sample = np.array(sampled[:n_obs])
        q_boot = np.maximum(np.expm1(np.log1p(pred_obs) + res_sample), 1.0)
        try:
            b_qi, b_di, b_b, _ = fit_modified_hyperbolic(t_post, q_boot, d_min_annual=d_min_annual)
            fut_vol = float(np.sum(modified_hyperbolic_rate(t_future, b_qi, b_di, b_b, d_min_m)))
            eurs.append(cum_pre_peak + cum_actual_post + fut_vol)
        except Exception:
            continue

    if len(eurs) < 5:
        fut_det = float(np.sum(modified_hyperbolic_rate(t_future, qi, di, b, d_min_m)))
        det_eur = cum_pre_peak + cum_actual_post + fut_det
        return det_eur * 1.15, det_eur, det_eur * 0.85

    arr = np.array(eurs)
    p90 = float(np.percentile(arr, 10))
    p50 = float(np.percentile(arr, 50))
    p10 = float(np.percentile(arr, 90))
    return p10, p50, p90


@dataclass
class WellDCAResult:
    api_10: str
    lease_no: str
    county_name: str
    sub_basin: str
    operator_name_norm: str
    active_oil_months: int
    fit_months: int
    holdout_months: int
    mod_hyp_qi: float
    mod_hyp_di_monthly: float
    mod_hyp_b: float
    mod_hyp_d_min_annual: float
    arps_qi: float
    arps_di_monthly: float
    arps_b: float
    exp_qi: float
    exp_di_monthly: float
    mod_hyp_mape: float
    arps_mape: float
    exp_mape: float
    mod_hyp_rmse: float
    arps_rmse: float
    exp_rmse: float
    mod_hyp_bias_pct: float
    arps_bias_pct: float
    exp_bias_pct: float
    eur_30yr_p10_bbl: float
    eur_30yr_p50_bbl: float
    eur_30yr_p90_bbl: float
    cum_oil_to_date_bbl: float
    peak_offset_month: int


def run_dca_suite(
    wells_df: pd.DataFrame,
    prod_df: pd.DataFrame,
    holdout_months: int = 12,
    min_post_peak_months: int = 24,
    d_min_annual: float = DEFAULT_D_MIN_ANNUAL,
    n_boot: int = 80,
) -> tuple[pd.DataFrame, dict[str, list[dict[str, Any]]]]:
    """Run DCA fitting, out-of-sample backtesting, and bootstrap EUR across all eligible wells."""
    d_min_m = annual_effective_to_monthly_nominal(d_min_annual)
    results: list[dict[str, Any]] = []
    curves_by_api: dict[str, list[dict[str, Any]]] = {}

    well_meta = wells_df.set_index("api_10").to_dict(orient="index")

    for api_10, grp in prod_df.groupby("api_10"):
        if api_10 not in well_meta:
            continue
        g = grp.sort_values("production_month").reset_index(drop=True)
        pos_mask = g["oil_bbl"].to_numpy(dtype=float) > 0.0
        if int(np.sum(pos_mask)) < min_post_peak_months:
            continue

        g_pos = g.loc[pos_mask].reset_index(drop=True)
        search_end = min(6, len(g_pos))
        peak_idx = int(np.argmax(g_pos["oil_bbl"].to_numpy(dtype=float)[:search_end]))
        cum_pre_peak = float(g_pos["oil_bbl"].iloc[:peak_idx].sum())

        g_post = g_pos.iloc[peak_idx:].reset_index(drop=True)
        if len(g_post) < min_post_peak_months:
            continue

        t_all = np.arange(len(g_post), dtype=float)
        q_all = g_post["oil_bbl"].to_numpy(dtype=float)

        # Out-of-sample temporal split: hold out last holdout_months producing months
        split = len(g_post) - holdout_months
        if split < 12:
            continue
        t_train, q_train = t_all[:split], q_all[:split]
        t_test, q_test = t_all[split:], q_all[split:]

        mh_qi_tr, mh_di_tr, mh_b_tr, _ = fit_modified_hyperbolic(t_train, q_train, d_min_annual=d_min_annual)
        ah_qi_tr, ah_di_tr, ah_b_tr = fit_arps_hyperbolic(t_train, q_train)
        ex_qi_tr, ex_di_tr = fit_exponential(t_train, q_train)

        mh_pred_test = modified_hyperbolic_rate(t_test, mh_qi_tr, mh_di_tr, mh_b_tr, d_min_m)
        ah_pred_test = arps_hyperbolic_rate(t_test, ah_qi_tr, ah_di_tr, ah_b_tr)
        ex_pred_test = exponential_rate(t_test, ex_qi_tr, ex_di_tr)

        mh_mape, mh_rmse, mh_bias = compute_error_metrics(q_test, mh_pred_test)
        ah_mape, ah_rmse, ah_bias = compute_error_metrics(q_test, ah_pred_test)
        ex_mape, ex_rmse, ex_bias = compute_error_metrics(q_test, ex_pred_test)
        if np.isnan(mh_mape) or np.isnan(ah_mape) or np.isnan(ex_mape):
            continue

        mh_qi, mh_di, mh_b, _ = fit_modified_hyperbolic(t_all, q_all, d_min_annual=d_min_annual)
        ah_qi, ah_di, ah_b = fit_arps_hyperbolic(t_all, q_all)
        ex_qi, ex_di = fit_exponential(t_all, q_all)

        p10, p50, p90 = bootstrap_eur_p10_p50_p90(
            t_all, q_all, cum_pre_peak, mh_qi, mh_di, mh_b,
            d_min_annual=d_min_annual, n_boot=n_boot, seed=42,
        )

        meta = well_meta[api_10]
        cum_to_date = float(g["oil_bbl"].sum())

        results.append(
            {
                "api_10": api_10,
                "lease_no": str(meta["lease_no"]),
                "county_name": str(meta["county_name"]),
                "sub_basin": str(meta["sub_basin"]),
                "operator_name_norm": str(meta["operator_name_norm"]),
                "active_oil_months": int(len(g_pos)),
                "fit_months": int(split),
                "holdout_months": int(holdout_months),
                "mod_hyp_qi": round(mh_qi, 2),
                "mod_hyp_di_monthly": round(mh_di, 6),
                "mod_hyp_b": round(mh_b, 4),
                "mod_hyp_d_min_annual": d_min_annual,
                "arps_qi": round(ah_qi, 2),
                "arps_di_monthly": round(ah_di, 6),
                "arps_b": round(ah_b, 4),
                "exp_qi": round(ex_qi, 2),
                "exp_di_monthly": round(ex_di, 6),
                "mod_hyp_mape": round(mh_mape, 2),
                "arps_mape": round(ah_mape, 2),
                "exp_mape": round(ex_mape, 2),
                "mod_hyp_rmse": round(mh_rmse, 2),
                "arps_rmse": round(ah_rmse, 2),
                "exp_rmse": round(ex_rmse, 2),
                "mod_hyp_bias_pct": round(mh_bias, 2),
                "arps_bias_pct": round(ah_bias, 2),
                "exp_bias_pct": round(ex_bias, 2),
                "eur_30yr_p10_bbl": round(p10, 1),
                "eur_30yr_p50_bbl": round(p50, 1),
                "eur_30yr_p90_bbl": round(p90, 1),
                "cum_oil_to_date_bbl": round(cum_to_date, 1),
            }
        )

        mh_full_pred = modified_hyperbolic_rate(t_all, mh_qi, mh_di, mh_b, d_min_m)
        ah_full_pred = arps_hyperbolic_rate(t_all, ah_qi, ah_di, ah_b)
        mh_oos_pred = modified_hyperbolic_rate(t_all, mh_qi_tr, mh_di_tr, mh_b_tr, d_min_m)

        series = []
        for idx in range(len(g_post)):
            dt_val = g_post["production_month"].iloc[idx]
            dt_str = pd.Timestamp(dt_val).strftime("%Y-%m")
            series.append(
                {
                    "m": dt_str,
                    "t": int(idx),
                    "oil": round(float(q_all[idx]), 1),
                    "boe": round(float(g_post["boe"].iloc[idx]), 1),
                    "mh": round(float(mh_full_pred[idx]), 1),
                    "arps": round(float(ah_full_pred[idx]), 1),
                    "oos": round(float(mh_oos_pred[idx]), 1) if idx >= split else None,
                    "holdout": bool(idx >= split),
                }
            )
        curves_by_api[api_10] = series

    return pd.DataFrame(results), curves_by_api
