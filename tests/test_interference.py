"""Unit tests for parent-child spacing and interference statistics."""

from __future__ import annotations

import pandas as pd
import pytest

from permian_analytics.interference import (
    analyze_parent_child_interference,
    assign_spacing_bucket,
    haversine_ft,
)


def test_haversine_ft_known_distances():
    # Identical point = 0 ft
    assert haversine_ft(31.9973, -102.0779, 31.9973, -102.0779) == pytest.approx(0.0, abs=1e-6)
    # 1 degree latitude ~ 364,000 ft (~69 miles)
    d = haversine_ft(31.0, -102.0, 32.0, -102.0)
    assert 362_000 < d < 366_000


def test_spacing_bucket_boundaries():
    assert assign_spacing_bucket(500.0) == "<660 ft"
    assert assign_spacing_bucket(660.0) == "660-1320 ft"
    assert assign_spacing_bucket(1320.0) == "1320-2640 ft"
    assert assign_spacing_bucket(3000.0) == ">2640 ft"


def test_parent_child_pairing_requires_earlier_parent():
    wells = pd.DataFrame(
        [
            {
                "api_10": "42-329-00001",
                "county_name": "MIDLAND",
                "sub_basin": "Midland Basin",
                "operator_name_norm": "OP A",
                "latitude_nad83": 31.9000,
                "longitude_nad83": -102.1000,
                "first_oil_month": "2019-01-01",
                "active_oil_months": 36,
                "cum_12m_oil_bbl": 150000.0,
                "cum_12m_boe": 210000.0,
            },
            {
                "api_10": "42-329-00002",
                "county_name": "MIDLAND",
                "sub_basin": "Midland Basin",
                "operator_name_norm": "OP A",
                "latitude_nad83": 31.9012,  # ~437 ft north
                "longitude_nad83": -102.1000,
                "first_oil_month": "2020-06-01",
                "active_oil_months": 24,
                "cum_12m_oil_bbl": 112500.0,
                "cum_12m_boe": 160000.0,
            },
        ]
    )
    pairs_df, summary = analyze_parent_child_interference(wells)
    assert len(pairs_df) == 1
    row = pairs_df.iloc[0]
    assert row["child_api_10"] == "42-329-00002"
    assert row["parent_api_10"] == "42-329-00001"
    assert row["spacing_bucket"] == "<660 ft"
    assert row["months_between_first_oil"] == 17
    assert row["oil_ratio_child_to_parent"] == pytest.approx(0.75, abs=1e-4)
    assert len(summary["buckets"]) == 4
