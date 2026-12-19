"""Integration test verifying DuckDB marts and exported dashboard.json artifacts."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_duckdb_marts_and_dashboard_artifacts_exist_and_are_valid():
    db_path = REPO_ROOT / "data" / "permian.duckdb"
    dash_path = REPO_ROOT / "docs" / "data" / "dashboard.json"
    assert db_path.exists(), "Run make demo before pytest integration tests"
    assert dash_path.exists(), "Expected docs/data/dashboard.json"

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        wells_n = con.execute("SELECT COUNT(*) FROM main_marts.dim_wells").fetchone()[0]
        prod_n = con.execute("SELECT COUNT(*) FROM main_marts.fct_monthly_production").fetchone()[0]
        dca_n = con.execute("SELECT COUNT(*) FROM main_marts.fct_decline_forecasts").fetchone()[0]
        pairs_n = con.execute("SELECT COUNT(*) FROM main_marts.fct_parent_child_pairs").fetchone()[0]
        assert wells_n >= 100
        assert prod_n >= 10_000
        assert dca_n >= 100
        assert pairs_n >= 50
    finally:
        con.close()

    payload = json.loads(dash_path.read_text(encoding="utf-8"))
    assert payload["kpis"]["total_wells"] == wells_n
    assert payload["kpis"]["backtested_wells"] == dca_n
    assert len(payload["backtest"]["models"]) == 3
    assert len(payload["wells"]) >= 20
