"""Geocode unique prescriber practice addresses with the free US Census batch geocoder.

Only street, city, state and ZIP of practice locations are sent (public business
addresses; no names or NPIs). Results are cached so reruns only send new addresses.

Usage:  uv run python -m mh_deserts.geocode
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

import httpx
import polars as pl

ROOT = Path(__file__).resolve().parents[2]
LOCS = ROOT / "data" / "interim" / "prescriber_locations.parquet"
CACHE = ROOT / "data" / "interim" / "geocoded_addresses.parquet"
URL = "https://geocoding.geo.census.gov/geocoder/geographies/addressbatch"
BATCH = 2000  # the service allows 10k, smaller batches time out less


def unique_addresses() -> pl.DataFrame:
    return (
        pl.read_parquet(LOCS)
        .select("address_1", "city", "state", "zip5")
        .unique()
        .sort("zip5", "address_1")
        .with_row_index("addr_id")
    )


def geocode_batch(rows: pl.DataFrame) -> pl.DataFrame:
    buf = io.StringIO()
    w = csv.writer(buf)
    for r in rows.iter_rows(named=True):
        w.writerow([r["addr_id"], r["address_1"], r["city"], r["state"], r["zip5"]])
    resp = httpx.post(
        URL,
        data={"benchmark": "Public_AR_Current", "vintage": "Census2020_Current"},
        files={"addressFile": ("addresses.csv", buf.getvalue(), "text/csv")},
        timeout=600,
    )
    resp.raise_for_status()
    out = []
    for rec in csv.reader(io.StringIO(resp.text)):
        rec += [""] * (12 - len(rec))
        lon, lat = (rec[5].split(",") + ["", ""])[:2] if rec[5] else ("", "")
        out.append({
            "addr_id": int(rec[0]), "match": rec[2], "match_type": rec[3], "matched_address": rec[4],
            "lon": float(lon) if lon else None, "lat": float(lat) if lat else None,
            "tract_geoid": (rec[8] + rec[9] + rec[10]) if rec[10] else None,
        })
    return pl.DataFrame(out)


def run() -> pl.DataFrame:
    addrs = unique_addresses()
    done = pl.read_parquet(CACHE) if CACHE.exists() else None
    todo = addrs if done is None else addrs.join(done.select("address_1", "zip5"), on=["address_1", "zip5"], how="anti")
    parts = [] if done is None else [done]
    for i in range(0, todo.height, BATCH):
        chunk = todo.slice(i, BATCH)
        res = geocode_batch(chunk)
        parts.append(chunk.join(res, on="addr_id", how="left").drop("addr_id"))
        print(f"  geocoded {min(i + BATCH, todo.height)}/{todo.height}")
    out = pl.concat(parts, how="diagonal_relaxed") if parts else done
    out.write_parquet(CACHE)
    return out


if __name__ == "__main__":
    g = run()
    print(g.group_by("match").len().sort("len", descending=True))
