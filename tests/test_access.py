import numpy as np
import polars as pl

from mh_deserts.access import npi_min_times


def test_npi_min_times_takes_nearest_location_per_prescriber():
    # 2 tracts x 3 points; prescriber A practices at points 0 and 2, B at point 1
    m = np.array([[10, 50, 5], [40, np.nan, 60]], dtype=np.float32)
    dest = pl.DataFrame({"npi": ["A", "B", "A"], "point_id": [0, 1, 2],
                         "prescriber_type": ["Psychiatrist", "Psychiatric NP", "Psychiatrist"]})
    t, types = npi_min_times(m, dest)
    assert t.tolist() == [[5, 50], [40, np.inf]]   # unreachable becomes inf, not a fake 0
    assert types.tolist() == ["Psychiatrist", "Psychiatric NP"]


def test_two_step_floating_catchment_by_hand():
    # tract populations and which prescribers each tract reaches
    pop = np.array([1000.0, 3000.0])
    reach = np.array([[True, False], [True, True]])
    pop_in = pop @ reach                     # prescriber 0 serves 4000 people, prescriber 1 serves 3000
    r = 1 / pop_in
    access = 100_000 * (reach @ r)
    assert np.allclose(access, [25.0, 25.0 + 100_000 / 3000])
    # total "supply" is conserved: sum(access * pop) / 100k equals number of prescribers
    assert np.isclose((access * pop).sum() / 100_000, 2.0)
