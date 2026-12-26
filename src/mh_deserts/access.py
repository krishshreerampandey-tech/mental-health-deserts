"""Turn the drive-time matrix into per-tract access measures at several drive-time limits.

For each limit T (minutes) and each tract i:
  - n_psy, n_np: distinct prescribers (by NPI) with any practice point within T minutes.
  - a_psy, a_np: two-step floating catchment area (2SFCA) access, prescribers per 100k people:
        step 1, each prescriber j: R_j = 1 / (population of tracts within T of j)
        step 2, each tract i:      A_i = 100,000 * sum of R_j over prescribers within T of i
    Split by type so the page can apply ghost-adjustment weights (A_adj = w_psy*a_psy + w_np*a_np).
  - nearest: minutes to the closest prescriber of either type.

Usage:  uv run python -m mh_deserts.access
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parents[2]
INT = ROOT / "data" / "interim"
LIMITS = [10, 15, 20, 30, 45, 60, 75, 90, 110, 120]  # includes CMS MA psychiatry limits 20/45/60/75/110


def npi_min_times(m: np.ndarray, dest: pl.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Collapse point-level times to prescriber-level (min over each NPI's points)."""
    d = dest.select("npi", "point_id", "prescriber_type").sort("npi", "point_id")
    npis = d["npi"].unique(maintain_order=True)
    starts = np.flatnonzero(np.r_[True, d["npi"].to_numpy()[1:] != d["npi"].to_numpy()[:-1]])
    cols = d["point_id"].to_numpy()
    mm = np.where(np.isnan(m), np.inf, m)
    t_npi = np.minimum.reduceat(mm[:, cols], starts, axis=1)
    types = d.unique("npi", keep="first", maintain_order=True)["prescriber_type"].to_numpy()
    assert len(types) == len(npis) == t_npi.shape[1]
    return t_npi, types


def build() -> dict:
    tracts = pl.read_parquet(INT / "tracts.parquet")
    dest = pl.read_parquet(INT / "destinations.parquet")
    m = np.load(INT / "drive_minutes.npy")
    t_npi, types = npi_min_times(m, dest)
    pop = tracts["pop"].to_numpy().astype(np.float64)
    is_psy = types == "Psychiatrist"
    out = {"limits": LIMITS, "n_psy": [], "n_np": [], "a_psy": [], "a_np": []}
    for T in LIMITS:
        reach = t_npi <= T                                   # tracts x prescribers
        pop_in = pop @ reach                                 # population within T of each prescriber
        r = np.divide(1.0, pop_in, out=np.zeros_like(pop_in), where=pop_in > 0)
        for typ, mask in (("psy", is_psy), ("np", ~is_psy)):
            sub = reach[:, mask]
            out[f"n_{typ}"].append(sub.sum(axis=1).astype(int).tolist())
            out[f"a_{typ}"].append(np.round(100_000 * (sub @ r[mask]), 2).tolist())
    nearest = np.min(t_npi, axis=1)
    out["nearest"] = [None if not np.isfinite(x) else round(float(x), 1) for x in nearest]
    (INT / "access.json").write_text(json.dumps(out))
    return out


if __name__ == "__main__":
    o = build()
    tracts = pl.read_parquet(INT / "tracts.parquet")
    pop = tracts["pop"].to_numpy()
    for k, T in enumerate(o["limits"]):
        zero = (np.array(o["n_psy"][k]) + np.array(o["n_np"][k])) == 0
        print(f"  {T:>3} min: {pop[zero].sum():>11,} people ({pop[zero].sum() / pop.sum():.2%}) with no prescriber in reach")
