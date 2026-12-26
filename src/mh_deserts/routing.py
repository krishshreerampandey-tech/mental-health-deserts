"""Drive times (minutes) from every census tract's population center to every prescriber point.

Uses a local OSRM server (car profile, OpenStreetMap California extract), table service.
Start it first:
    osrm-routed --algorithm mld --max-table-size 12000 -p 5055 data/raw/osm/california-latest.osrm

Usage:  uv run python -m mh_deserts.routing
"""

from __future__ import annotations

import time
from pathlib import Path

import httpx
import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parents[2]
INT = ROOT / "data" / "interim"
OSRM = "http://127.0.0.1:5055"
CHUNK = 40  # origins per request; every request carries all destinations


def table(origins: np.ndarray, dests: np.ndarray, client: httpx.Client) -> np.ndarray:
    coords = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in np.vstack([origins, dests]))
    n_o = len(origins)
    params = {
        "sources": ";".join(map(str, range(n_o))),
        "destinations": ";".join(map(str, range(n_o, n_o + len(dests)))),
        "annotations": "duration",
        "skip_waypoints": "true",
    }
    r = client.get(f"{OSRM}/table/v1/driving/{coords}", params=params)
    r.raise_for_status()
    d = r.json()
    if d.get("code") != "Ok":
        raise RuntimeError(d)
    m = np.array([[np.nan if x is None else x for x in row] for row in d["durations"]], dtype=np.float32)
    return m / 60.0


def run() -> np.ndarray:
    tracts = pl.read_parquet(INT / "tracts.parquet")
    pts = pl.read_parquet(INT / "destinations.parquet").select("point_id", "lat", "lon").unique().sort("point_id")
    assert pts["point_id"].to_list() == list(range(pts.height)), "point ids must be 0..n-1"
    O = tracts.select("lat", "lon").to_numpy()
    D = pts.select("lat", "lon").to_numpy()
    out = np.full((len(O), len(D)), np.nan, dtype=np.float32)
    t0 = time.time()
    with httpx.Client(timeout=300) as client:
        for i in range(0, len(O), CHUNK):
            out[i:i + CHUNK] = table(O[i:i + CHUNK], D, client)
            if (i // CHUNK) % 25 == 0:
                print(f"  {i + CHUNK:>5}/{len(O)} origins  ({time.time() - t0:.0f}s)")
    np.save(INT / "drive_minutes.npy", out)
    return out


if __name__ == "__main__":
    m = run()
    nearest = np.nanmin(m, axis=1)
    print(f"matrix {m.shape}, unreachable pairs {np.isnan(m).mean():.2%}, "
          f"median nearest prescriber point {np.nanmedian(nearest):.1f} min, max {np.nanmax(nearest):.0f} min")
