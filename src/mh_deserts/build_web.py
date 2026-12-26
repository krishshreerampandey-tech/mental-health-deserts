"""Package everything the interactive page needs into one compact JSON file.

Aggregates only: tract-level counts and access scores, county names, the pixel grid,
and statewide prescriber counts. No provider names, NPIs or addresses.

Usage:  uv run python -m mh_deserts.build_web [--out PATH]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[2]
INT = ROOT / "data" / "interim"
SITE = ROOT.parent / "krishshreerampandey-tech.github.io" / "projects" / "mental-health-deserts"


def cell_tracts(grid: dict, tracts: pl.DataFrame) -> list[list[int]]:
    """Each cell lists the tracts whose population center falls inside it; if none, the tract containing it."""
    cols, rows = grid["cols"], grid["rows"]
    c = ((tracts["lon"].to_numpy() - grid["lon0"]) / grid["dlon"]).astype(int)
    r = ((grid["lat1"] - tracts["lat"].to_numpy()) / grid["dlat"]).astype(int)
    by_cell: dict[int, list[int]] = {}
    for i, (rr, cc) in enumerate(zip(r, c)):
        if 0 <= rr < rows and 0 <= cc < cols:
            by_cell.setdefault(int(rr * cols + cc), []).append(i)
    out = []
    for k, t in enumerate(grid["cells"]):
        if t < 0:
            out.append([])
        else:
            out.append(by_cell.get(k, [t]))
    return out


def cell_population(grid: dict, tracts: pl.DataFrame, ct: list[list[int]]) -> list[int]:
    """Residents per pixel: each tract's population spread evenly over the pixels it covers;
    tracts too small to cover any pixel put all their people in the pixel holding their center."""
    pop = tracts["pop"].to_list()
    n_cells: dict[int, int] = {}
    for t in grid["cells"]:
        if t >= 0:
            n_cells[t] = n_cells.get(t, 0) + 1
    out = [0.0] * len(grid["cells"])
    for k, t in enumerate(grid["cells"]):
        if t >= 0:
            out[k] += pop[t] / n_cells[t]
    for k, ts in enumerate(ct):
        for t in ts:
            if t not in n_cells:
                out[k] += pop[t]
    return [round(x) for x in out]


def build(out_dir: Path) -> Path:
    tracts = pl.read_parquet(INT / "tracts.parquet")
    access = json.loads((INT / "access.json").read_text())
    grid = json.loads((INT / "grid.json").read_text())
    ghost = json.loads((INT / "ghost_factors.json").read_text())
    dest = pl.read_parquet(INT / "destinations.parquet")
    geo = pl.read_parquet(INT / "geocoded_addresses.parquet")

    ct = cell_tracts(grid, tracts)
    counties = sorted(tracts["county"].drop_nulls().unique().to_list())
    cidx = {c: i for i, c in enumerate(counties)}

    # prescribers practicing in each county (by geocoded tract of any of their points)
    pts = (
        pl.read_parquet(INT / "prescriber_locations.parquet")
        .join(geo.select("address_1", "zip5", "tract_geoid"), on=["address_1", "zip5"], how="left")
        .drop_nulls("tract_geoid")
        .join(tracts.select(pl.col("geoid").alias("tract_geoid"), "county"), on="tract_geoid")
    )
    per_county = pts.group_by("county", "prescriber_type").agg(pl.col("npi").n_unique().alias("n"))
    pc = {c: {"psy": 0, "np": 0} for c in counties}
    for r in per_county.iter_rows(named=True):
        pc[r["county"]]["psy" if r["prescriber_type"] == "Psychiatrist" else "np"] = r["n"]

    data = {
        "meta": {
            "snapshot": "Medicare Doctors & Clinicians, Dec 2026; Census 2020; HRSA HPSA (current)",
            "n_psy": int(dest.filter(pl.col("prescriber_type") == "Psychiatrist")["npi"].n_unique()),
            "n_np": int(dest.filter(pl.col("prescriber_type") == "Psychiatric NP")["npi"].n_unique()),
            "ghost": {
                "psy": round(ghost["Psychiatrist"]["p_bad"], 4),
                "np": round(ghost["Psychiatric NP"]["p_bad"], 4),
                "range_psy": [round(ghost["Psychiatrist"]["p_bad_lo"], 3), round(ghost["Psychiatrist"]["p_bad_hi"], 3)],
                "range_np": [round(ghost["Psychiatric NP"]["p_bad_lo"], 3), round(ghost["Psychiatric NP"]["p_bad_hi"], 3)],
            },
        },
        "counties": counties,
        "county_prescribers": [[pc[c]["psy"], pc[c]["np"]] for c in counties],
        "tract": {
            "county": [cidx.get(c, -1) for c in tracts["county"].to_list()],
            "pop": tracts["pop"].to_list(),
            "hpsa": [int(x) for x in tracts["in_hpsa"].to_list()],
            "nearest": access["nearest"],
        },
        "limits": access["limits"],
        "n_psy": access["n_psy"], "n_np": access["n_np"], "a_psy": access["a_psy"], "a_np": access["a_np"],
        "grid": {"cols": grid["cols"], "rows": grid["rows"], "cells": ct, "cpop": cell_population(grid, tracts, ct)},
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "deserts.json"
    path.write_text(json.dumps(data, separators=(",", ":")))
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=SITE)
    p = build(ap.parse_args().out)
    print(f"wrote {p} ({p.stat().st_size / 1e6:.1f} MB)")
