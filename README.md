# Permian Well Analytics

[![CI](https://github.com/omoissy/permian-well-analytics/actions/workflows/ci.yml/badge.svg)](https://github.com/omoissy/permian-well-analytics/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

End-to-end Permian Basin oil & gas analytics engineering and reservoir modeling pipeline built on **100% real public Texas Railroad Commission (RRC) District 08** data, **DuckDB**, **dbt**, and **SciPy**.

**Live Interactive Dashboard (Mobile & Desktop):** [https://omoissy.github.io/permian-well-analytics/](https://omoissy.github.io/permian-well-analytics/)

## What It Solves

1. **Messy Texas RRC Public Data -> Tested Star Schema:** Texas RRC reports oil production at the lease level, carries recompleted wellbores under multiple lease numbers, and publishes recent cycles in arrears. This pipeline isolates single-well horizontal oil leases, deduplicates recompletions in staging, normalizes operator names, computes BOE (`oil_bbl + gas_mcf / 6.0`), and enforces 40 dbt schema and singular data quality tests.
2. **Honest Out-of-Sample Decline Curve Backtesting:** Fits **Modified Hyperbolic** (switching to 7%/yr terminal exponential decline), **Arps Hyperbolic**, and an **Exponential Baseline** strictly on pre-holdout months, scores 12-month held-out actuals (MAPE, RMSE, Bias), and computes circular block-bootstrap **P90 / P50 / P10 30-year EUR** intervals.
3. **Parent-Child Well Spacing Interference:** Joins official Texas RRC NAD83 surface coordinates to measure exact Haversine well-to-well spacing in feet and quantifies 12-month cumulative oil degradation across spacing buckets with 95% bootstrap CIs and a Mann-Whitney U test.
4. **Production Anomaly & Shut-In Detection:** Flags unexpected monthly oil drops (`<= -45%` vs. fitted Modified Hyperbolic curve and robust MAD z-score `<= -2.5`) strictly on filed RRC reports so unfiled arrears lag is never misclassified as a shut-in.

## Architecture

```mermaid
flowchart LR
    A[Texas RRC PDQ + Public GIS NAD83] --> B[scripts/fetch_data.py]
    B --> C[data/sample/*.csv]
    C --> D[scripts/load_duckdb.py -> DuckDB raw.*]
    D --> E[dbt staging: stg_rrc_wells, stg_rrc_monthly_production]
    E --> F[dbt core marts: dim_wells, dim_operators, fct_monthly_production, fct_well_completions]
    F --> G[src/permian_analytics: DCA + Backtest + Interference + Anomalies]
    G --> H[dbt analytics marts: fct_decline_forecasts, fct_parent_child_pairs]
    G --> I[docs/data/dashboard.json -> GitHub Pages UI]
```

## Verified Results (Real Texas RRC District 08 Dataset)

**Dataset Slice (`data/sample/`, retrieved Dec 18, 2026):**
- **149** deduplicated horizontal single-well oil leases (150 raw RRC lease records; 1 wellbore recompletion deduplicated in staging) across **Midland (50)**, **Martin (50)**, and **Reeves (49)** counties
- **14,852** monthly production records spanning **2015-09 through 2026-12** (**46.66 MMbbl** cumulative oil / **75.17 MMBOE**)
- **118** wells with >= 24 post-peak oil months evaluated in the 12-month out-of-sample backtest

### 12-Month Out-of-Sample DCA Backtest (n = 118 Wells)

| Model | Median MAPE | Mean MAPE | Median RMSE (bbl/mo) | Median Bias |
| --- | ---: | ---: | ---: | ---: |
| **Modified Hyperbolic (7% Dmin)** | **39.86%** | 103.60% | **258.3** | **+7.54%** |
| Arps Hyperbolic | 39.86% | 103.59% | 258.3 | +7.54% |
| Exponential Baseline | 41.84% | 78.56% | 286.4 | -24.04% |

- Median 30-year **P50 EUR** across backtested wells: **449.2 kbbl**.
- Exponential decline systematically under-forecasts long-tail Permian horizontal production (**-24.04% median bias**). Modified Hyperbolic matches Arps over the 3-to-5 year holdout window while bounding 30-year reserves with a 7%/yr terminal exponential switch.

### Parent-Child Spacing Interference (n = 116 Pairs)

| Spacing Bucket | Pairs | Median Child 12m Oil | Median Parent 12m Oil | Median Child/Parent Ratio | 95% Bootstrap CI |
| --- | ---: | ---: | ---: | ---: | ---: |
| `<660 ft` | 12 | 134,715 bbl | 149,670 bbl | **1.052x** | [0.772, 1.464] |
| `660-1320 ft` | 8 | 138,512 bbl | 142,186 bbl | **1.065x** | [0.685, 1.576] |
| `1320-2640 ft` | 17 | 162,499 bbl | 132,713 bbl | **1.059x** | [0.783, 1.345] |
| `>2640 ft` | 79 | 153,903 bbl | 108,885 bbl | **1.422x** | [1.247, 1.547] |

- **Mann-Whitney U test** (tight `<1,320 ft`, n = 20, median **1.065x** vs. wide `>=1,320 ft`, n = 96, median **1.323x**): **U = 680.0, p = 0.0411**.

## Quickstart

```bash
git clone https://github.com/omoissy/permian-well-analytics.git
cd permian-well-analytics
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Run full DuckDB + dbt + Reservoir Analytics + Dashboard JSON build
make demo

# Run pytest unit/integration tests + all 40 dbt data tests
make test

# Optional: fetch a fresh slice directly from public Texas RRC endpoints
make fetch
```

## Data Sources & Licenses

- **Texas Railroad Commission Production Data Query (PDQ)** — Lease Production by Cycle & Well Completion Directory (queried via [EZRRC public RRC mirror](https://ezrrc.com/api/docs/), upstream: [Texas RRC Data Sets](https://www.rrc.state.tx.us/resource-center/research/data-sets-available-for-download/)). Public Domain (Texas Government Code / RRC Public Records).
- **Texas Railroad Commission Public GIS Map Viewer** — Well Locations NAD83 (`gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/1`). Public Domain.
- **Optional FracFocus Bulk Completion Data** — Supported in `scripts/fetch_data.py` via `https://www.fracfocusdata.org/digitaldownload/FracFocusCSV.zip`.

## License

MIT License — see [LICENSE](LICENSE).
