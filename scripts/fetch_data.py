#!/usr/bin/env python3
"""Fetch real public Texas Railroad Commission (RRC) District 08 Permian Basin well data.

Sources:
  1. Texas RRC PDQ Well Completion Directory & Lease Production by Cycle
     (queried via EZRRC's public RRC warehouse mirror, upstream: rrc.state.tx.us)
  2. Texas RRC Public GIS Map Viewer (MapServer Layer 1) for NAD83 coordinates
  3. Optional FracFocus bulk CSV download (https://www.fracfocusdata.org/digitaldownload/FracFocusCSV.zip)
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

EZRRC_BASE = "https://ezrrc.com/api/v1/datasets"
RRC_GIS_URL = (
    "https://gis.rrc.texas.gov/server/rest/services/rrc_public/"
    "RRC_Public_Viewer_Srvs/MapServer/1/query"
)
FRACFOCUS_ZIP_URL = "https://www.fracfocusdata.org/digitaldownload/FracFocusCSV.zip"

DEFAULT_COUNTIES = ["329", "317", "389"]  # Midland, Martin, Reeves


def fetch_single_well_leases(
    session: requests.Session,
    counties: list[str],
    min_lease_no: str = "48000",
    max_wells_per_county: int = 50,
) -> list[dict[str, Any]]:
    """Fetch District 08 single-well horizontal oil leases from Texas RRC PDQ."""
    cols = (
        "oil_gas_code,district_no,lease_no,well_no,api_county_code,api_unique_no,"
        "district_name,county_name,wellbore_shutin_dt,well_14b2_status_code"
    )
    all_rows: list[dict[str, Any]] = []
    for cnty in counties:
        url = (
            f"{EZRRC_BASE}/pdq-well-completion/rows/"
            f"?filter.district_no.eq=10&filter.oil_gas_code.eq=O"
            f"&filter.api_county_code.eq={cnty}&filter.lease_no.gte={min_lease_no}"
            f"&select={cols}&limit=1000&order=lease_no"
        )
        resp = session.get(url, timeout=30)
        resp.raise_for_status()
        all_rows.extend(resp.json().get("results", []))

    by_lease: dict[str, list[dict[str, Any]]] = {}
    for row in all_rows:
        by_lease.setdefault(row["lease_no"], []).append(row)

    selected: list[dict[str, Any]] = []
    per_county: dict[str, int] = {}
    for lease_rows in by_lease.values():
        if len(lease_rows) != 1:
            continue
        w = lease_rows[0]
        well_no = str(w.get("well_no") or "").strip().upper()
        if "H" not in well_no:
            continue
        cnty = w["api_county_code"]
        if per_county.get(cnty, 0) >= max_wells_per_county:
            continue
        per_county[cnty] = per_county.get(cnty, 0) + 1
        selected.append(w)

    return selected


def enrich_gis_coordinates(
    session: requests.Session, wells: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Attach official Texas RRC NAD83 surface coordinates via RRC Public GIS MapServer."""
    coords: dict[str, dict[str, Any]] = {}
    api8_list = [
        f"{str(w['api_county_code']).zfill(3)}{str(w['api_unique_no']).zfill(5)}"
        for w in wells
    ]
    for i in range(0, len(api8_list), 100):
        batch = api8_list[i : i + 100]
        in_clause = ",".join(f"'{a}'" for a in batch)
        resp = session.get(
            RRC_GIS_URL,
            params={
                "where": f"API IN ({in_clause})",
                "outFields": "API,GIS_LAT83,GIS_LONG83,GIS_SYMBOL_DESCRIPTION",
                "returnGeometry": "false",
                "f": "json",
            },
            timeout=30,
        )
        resp.raise_for_status()
        for feat in resp.json().get("features", []):
            attrs = feat.get("attributes") or {}
            lat = attrs.get("GIS_LAT83")
            lon = attrs.get("GIS_LONG83")
            if attrs.get("API") and isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
                coords[str(attrs["API"])] = {
                    "latitude_nad83": lat,
                    "longitude_nad83": lon,
                    "gis_symbol_description": attrs.get("GIS_SYMBOL_DESCRIPTION") or "",
                }

    enriched: list[dict[str, Any]] = []
    for w in wells:
        c = str(w["api_county_code"]).zfill(3)
        u = str(w["api_unique_no"]).zfill(5)
        api8 = f"{c}{u}"
        if api8 not in coords:
            continue
        enriched.append(
            {
                "api_10": f"42-{c}-{u}",
                "api_8": api8,
                "api_county_code": c,
                "api_unique_no": u,
                "district_no": w["district_no"],
                "district_name": w["district_name"],
                "lease_no": w["lease_no"],
                "well_no": w["well_no"],
                "oil_gas_code": w["oil_gas_code"],
                "county_name": w["county_name"],
                **coords[api8],
                "wellbore_shutin_dt": w.get("wellbore_shutin_dt") or "000000",
                "well_14b2_status_code": w.get("well_14b2_status_code") or "N",
            }
        )
    return enriched


def fetch_monthly_production(
    session: requests.Session, lease_nos: list[str]
) -> list[dict[str, Any]]:
    """Fetch monthly oil and casinghead gas production from Texas RRC PDQ Lease Cycle."""
    cols = (
        "oil_gas_code,district_no,lease_no,cycle_year,cycle_month,cycle_year_month,"
        "operator_no,operator_name,field_no,field_name,lease_name,"
        "prod_report_filed_flag,lease_oil_prod_vol,lease_csgd_prod_vol,"
        "lease_gas_prod_vol,lease_cond_prod_vol"
    )
    rows: list[dict[str, Any]] = []
    for i in range(0, len(lease_nos), 10):
        batch = lease_nos[i : i + 10]
        cursor = None
        while True:
            params: dict[str, Any] = {
                "filter.district_no.eq": "10",
                "filter.oil_gas_code.eq": "O",
                "filter.lease_no.in": ",".join(batch),
                "select": cols,
                "limit": 1000,
                "order": "cycle_year_month",
            }
            if cursor:
                params["cursor"] = cursor
            resp = session.get(f"{EZRRC_BASE}/pdq-lease-cycle/rows/", params=params, timeout=30)
            resp.raise_for_status()
            payload = resp.json()
            rows.extend(payload.get("results", []))
            if payload.get("has_more") and payload.get("next_cursor"):
                cursor = payload["next_cursor"]
            else:
                break
    return rows


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch live Permian Basin Texas RRC data.")
    parser.add_argument("--counties", default=",".join(DEFAULT_COUNTIES), help="Comma-separated 3-digit TX county codes")
    parser.add_argument("--max-wells-per-county", type=int, default=50)
    parser.add_argument("--out-dir", type=Path, default=Path("data/raw"))
    args = parser.parse_args()

    counties = [c.strip().zfill(3) for c in args.counties.split(",") if c.strip()]
    session = requests.Session()
    session.headers["User-Agent"] = "permian-well-analytics/0.1"

    print(f"Fetching single-well horizontal leases for counties {counties}...")
    raw_wells = fetch_single_well_leases(session, counties, max_wells_per_county=args.max_wells_per_county)
    wells = enrich_gis_coordinates(session, raw_wells)
    print(f"Enriched {len(wells)} wells with Texas RRC NAD83 coordinates.")

    prod = fetch_monthly_production(session, [w["lease_no"] for w in wells])
    print(f"Fetched {len(prod)} monthly production rows.")

    well_fields = [
        "api_10", "api_8", "api_county_code", "api_unique_no", "district_no",
        "district_name", "lease_no", "well_no", "oil_gas_code", "county_name",
        "latitude_nad83", "longitude_nad83", "gis_symbol_description",
        "wellbore_shutin_dt", "well_14b2_status_code",
    ]
    prod_fields = [
        "oil_gas_code", "district_no", "lease_no", "cycle_year", "cycle_month",
        "cycle_year_month", "operator_no", "operator_name", "field_no", "field_name",
        "lease_name", "prod_report_filed_flag", "lease_oil_prod_vol",
        "lease_csgd_prod_vol", "lease_gas_prod_vol", "lease_cond_prod_vol",
    ]

    write_csv(args.out_dir / "rrc_permian_wells.csv", wells, well_fields)
    write_csv(args.out_dir / "rrc_permian_monthly_production.csv", prod, prod_fields)
    (args.out_dir / "provenance.json").write_text(
        json.dumps(
            {
                "retrieved_utc": datetime.now(timezone.utc).isoformat(),
                "counties": counties,
                "well_count": len(wells),
                "monthly_production_rows": len(prod),
                "fracfocus_bulk_url": FRACFOCUS_ZIP_URL,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Saved raw files to {args.out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
