"""Unit tests for Decline Curve Analysis (DCA) models and backtest metrics."""

from __future__ import annotations

import numpy as np
import pytest

from permian_analytics.dca import (
    annual_effective_to_monthly_nominal,
    arps_hyperbolic_rate,
    bootstrap_eur_p10_p50_p90,
    compute_error_metrics,
    exponential_rate,
    fit_arps_hyperbolic,
    fit_exponential,
    fit_modified_hyperbolic,
    modified_hyperbolic_rate,
)


def test_annual_effective_to_monthly_nominal():
    d_m = annual_effective_to_monthly_nominal(0.07)
    assert 0.0055 < d_m < 0.0065
    with pytest.raises(ValueError):
        annual_effective_to_monthly_nominal(0.0)
    with pytest.raises(ValueError):
        annual_effective_to_monthly_nominal(1.0)


def test_modified_hyperbolic_matches_arps_early_and_exponential_late():
    t = np.arange(0, 360, dtype=float)
    d_min = annual_effective_to_monthly_nominal(0.07)
    mh = modified_hyperbolic_rate(t, qi=25000.0, di=0.25, b=1.1, d_min_monthly=d_min)
    arps = arps_hyperbolic_rate(t, qi=25000.0, di=0.25, b=1.1)
    # Early life matches Arps exactly
    assert np.allclose(mh[:12], arps[:12], rtol=1e-6)
    # Late life declines faster than unconstrained hyperbolic (prevents infinite EUR)
    assert mh[-1] < arps[-1]
    assert np.all(np.diff(mh) < 0)


def test_fit_recovers_known_modified_hyperbolic_parameters():
    t = np.arange(0, 48, dtype=float)
    d_min_annual = 0.07
    d_min_m = annual_effective_to_monthly_nominal(d_min_annual)
    q_true = modified_hyperbolic_rate(t, qi=30000.0, di=0.20, b=0.95, d_min_monthly=d_min_m)
    qi, di, b, d_out = fit_modified_hyperbolic(t, q_true, d_min_annual=d_min_annual)
    assert abs(qi - 30000.0) / 30000.0 < 0.02
    assert abs(di - 0.20) < 0.02
    assert abs(b - 0.95) < 0.05
    assert d_out == d_min_annual


def test_fit_arps_and_exponential_physical_bounds():
    t = np.arange(0, 36, dtype=float)
    q = exponential_rate(t, qi=18000.0, di=0.08)
    eqi, edi = fit_exponential(t, q)
    assert abs(eqi - 18000.0) / 18000.0 < 0.02
    assert abs(edi - 0.08) < 0.005

    aqi, adi, ab = fit_arps_hyperbolic(t, q)
    assert aqi > 0
    assert adi > 0
    assert 0.05 <= ab <= 1.5


def test_compute_error_metrics_and_bootstrap_ordering():
    actual = np.array([1000.0, 900.0, 800.0, 700.0])
    pred = np.array([1100.0, 900.0, 720.0, 700.0])
    mape, rmse, bias = compute_error_metrics(actual, pred)
    assert mape == pytest.approx(5.0, abs=0.01)
    assert rmse > 0
    assert abs(bias) < 1.0

    t = np.arange(0, 36, dtype=float)
    d_min_m = annual_effective_to_monthly_nominal(0.07)
    rng = np.random.default_rng(7)
    q = modified_hyperbolic_rate(t, 20000.0, 0.18, 0.9, d_min_m) * rng.lognormal(0, 0.08, size=len(t))
    p10, p50, p90 = bootstrap_eur_p10_p50_p90(t, q, 15000.0, 20000.0, 0.18, 0.9, n_boot=30, seed=42)
    # SPE-PRMS ordering: P90 <= P50 <= P10
    assert p90 <= p50 <= p10
    assert p90 > float(np.sum(q))
