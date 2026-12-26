"""Origins (census tracts), destinations (prescriber points) and the pixel grid.

- Tracts: 2020 population and population-weighted centers (Census CenPop2020).
- HRSA: tract is in a currently designated mental health HPSA (status Designated or
  Proposed For Withdrawal, which remain designated until withdrawn), either directly as a
  census-tract component or because its whole county is designated.
- Destinations: geocoded practice points; addresses the Census geocoder could not match
  fall back to their ZIP code's center (flagged).
- Grid: square cells (~3.5 km) over California; each cell is assigned the tract that
  contains its center, so the map can paint tract results as pixels.

Usage:  uv run python -m mh_deserts.geography
"""

from __future__ import annotations

import itertools
import json
from math import cos, radians
from pathlib import Path

import numpy as np
import polars as pl
import shapefile
from matplotlib.path import Path as MPath

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
INT = ROOT / "data" / "interim"
GHOST = ROOT.parent / "ghost-networks"
CELL_KM = 3.5
ACTIVE_HPSA = ("Designated", "Proposed For Withdrawal")


def county_names() -> dict[str, str]:
    gj = json.loads((GHOST / "app" / "data" / "ca_counties.geojson").read_text())
    return {f["id"]: f["properties"]["NAME"] for f in gj["features"]}


def tracts() -> pl.DataFrame:
    t = pl.read_csv(RAW / "census" / "cenpop2020_tract_06.txt", infer_schema_length=0)
    t = t.rename({t.columns[0]: "STATEFP"})
    t = t.select(
        (pl.col("STATEFP") + pl.col("COUNTYFP") + pl.col("TRACTCE")).alias("geoid"),
        (pl.col("STATEFP") + pl.col("COUNTYFP")).alias("county_fips"),
        pl.col("POPULATION").cast(pl.Int64).alias("pop"),
        pl.col("LATITUDE").cast(pl.Float64).alias("lat"),
        pl.col("LONGITUDE").cast(pl.Float64).alias("lon"),
    )
    names = county_names()
    t = t.with_columns(pl.col("county_fips").replace_strict(names, default=None).alias("county"))
    return t.join(hpsa_tracts(t), on="geoid", how="left").with_columns(pl.col("in_hpsa").fill_null(False))


def _tract_code(name: str) -> str | None:
    try:
        return f"{round(float(name) * 100):06d}"
    except ValueError:
        return None


def hpsa_tracts(t: pl.DataFrame) -> pl.DataFrame:
    h = pl.read_csv(RAW / "hrsa" / "hpsa_mh.csv", infer_schema_length=0, encoding="utf8-lossy",
                    truncate_ragged_lines=True)
    h = h.filter(
        (pl.col("Primary State Abbreviation") == "CA")
        & pl.col("HPSA Status").is_in(ACTIVE_HPSA)
        & pl.col("Designation Type").str.starts_with("HPSA Geographic")
        | (pl.col("Primary State Abbreviation") == "CA")
        & pl.col("HPSA Status").is_in(ACTIVE_HPSA)
        & (pl.col("Designation Type") == "HPSA Population")
    )
    fips = "State and County Federal Information Processing Standard Code"
    tr = h.filter(pl.col("HPSA Component Type Description") == "Census Tract").select(
        (pl.col(fips).str.zfill(5) + pl.col("HPSA Component Name").map_elements(_tract_code, return_dtype=pl.Utf8))
        .alias("geoid")
    )
    whole = h.filter(pl.col("HPSA Component Type Description").str.contains("(?i)county")).select(
        pl.col(fips).str.zfill(5).alias("county_fips")
    ).unique()
    from_county = t.join(whole, on="county_fips").select("geoid")
    return pl.concat([tr, from_county]).unique().drop_nulls().with_columns(pl.lit(True).alias("in_hpsa"))


def destinations() -> pl.DataFrame:
    """One row per (npi, practice point), with the point's coordinates."""
    locs = pl.read_parquet(INT / "prescriber_locations.parquet")
    geo = pl.read_parquet(INT / "geocoded_addresses.parquet")
    z = pl.read_csv(RAW / "census" / "2020_Gaz_zcta_national.txt", separator="\t", infer_schema_length=0)
    z = z.rename({c: c.strip() for c in z.columns}).select(
        pl.col("GEOID").alias("zip5"),
        pl.col("INTPTLAT").str.strip_chars().cast(pl.Float64).alias("zlat"),
        pl.col("INTPTLONG").str.strip_chars().cast(pl.Float64).alias("zlon"),
    )
    d = (
        locs.join(geo.select("address_1", "zip5", "lat", "lon", "match"), on=["address_1", "zip5"], how="left")
        .join(z, on="zip5", how="left")
        .with_columns(
            pl.col("lat").is_null().alias("zip_fallback"),
            pl.coalesce("lat", "zlat").alias("lat"),
            pl.coalesce("lon", "zlon").alias("lon"),
        )
        .drop_nulls(["lat", "lon"])
        .with_columns(pl.col("lat").round(5), pl.col("lon").round(5))
    )
    pts = d.select("lat", "lon").unique().sort("lat", "lon").with_row_index("point_id")
    d = d.join(pts, on=["lat", "lon"])
    return d.select("npi", "prescriber_type", "telehealth", "point_id", "lat", "lon", "zip_fallback").unique(
        ["npi", "point_id"]
    )


def grid(t: pl.DataFrame) -> dict:
    """Pixel grid over CA; each cell holds the index of the tract containing its center (-1 = outside)."""
    sf = shapefile.Reader(str(RAW / "census" / "tracts_shp" / "tl_2020_06_tract.shp"))
    idx = {g: i for i, g in enumerate(t["geoid"].to_list())}
    lon0, lon1, lat0, lat1 = -124.5, -114.1, 32.5, 42.05
    dlat = CELL_KM / 111.0
    dlon = CELL_KM / (111.0 * cos(radians(37.2)))
    cols, rows = int((lon1 - lon0) / dlon) + 1, int((lat1 - lat0) / dlat) + 1
    xs = lon0 + (np.arange(cols) + 0.5) * dlon
    ys = lat1 - (np.arange(rows) + 0.5) * dlat
    cx, cy = np.meshgrid(xs, ys)
    pts = np.column_stack([cx.ravel(), cy.ravel()])
    cell = np.full(len(pts), -1, dtype=np.int32)
    for sr in sf.iterShapeRecords():
        g = sr.record["GEOID"]
        if g not in idx or sr.record["ALAND"] == 0:
            continue
        s = sr.shape
        bx0, by0, bx1, by1 = s.bbox
        cand = np.where((pts[:, 0] >= bx0) & (pts[:, 0] <= bx1) & (pts[:, 1] >= by0) & (pts[:, 1] <= by1)
                        & (cell < 0))[0]
        if not len(cand):
            continue
        parts = list(s.parts) + [len(s.points)]
        inside = np.zeros(len(cand), dtype=bool)
        for a, b in itertools.pairwise(parts):
            inside ^= MPath(np.array(s.points[a:b])).contains_points(pts[cand])
        cell[cand[inside]] = idx[g]
    return {"cols": cols, "rows": rows, "cell_km": CELL_KM, "lon0": lon0, "lat1": lat1,
            "dlon": dlon, "dlat": dlat, "cells": cell.tolist()}


if __name__ == "__main__":
    t = tracts()
    t.write_parquet(INT / "tracts.parquet")
    print(f"tracts: {t.height:,}, population {t['pop'].sum():,}, in HRSA MH shortage area: "
          f"{t.filter('in_hpsa')['pop'].sum() / t['pop'].sum():.1%} of people")
    d = destinations()
    d.write_parquet(INT / "destinations.parquet")
    print(f"destinations: {d['npi'].n_unique():,} prescribers at {d['point_id'].n_unique():,} points "
          f"({d.filter('zip_fallback')['point_id'].n_unique()} ZIP-center fallbacks)")
    g = grid(t)
    (INT / "grid.json").write_text(json.dumps(g))
    filled = sum(c >= 0 for c in g["cells"])
    print(f"grid: {g['cols']}x{g['rows']}, {filled:,} land cells; tracts painted: {len(set(g['cells'])) - 1:,}")
