"""California mental health prescribers listed in Medicare, one row per practice location.

Prescriber = psychiatrist or psychiatric/mental-health nurse practitioner:
  - Medicare primary specialty PSYCHIATRY / GERIATRIC PSYCHIATRY / NEUROPSYCHIATRY, or
  - NPPES primary taxonomy 2084P08* (psychiatry subspecialties) for physicians, or
  - NPPES primary taxonomy 363LP0808X / 364SP08* (psychiatric NP / CNS) for nurse practitioners.

Usage:  uv run python -m mh_deserts.providers
"""

from __future__ import annotations

import glob
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
GHOST = ROOT.parent / "ghost-networks"
OUT = ROOT / "data" / "interim" / "prescriber_locations.parquet"

PSYCH_SPECS = ("PSYCHIATRY", "GERIATRIC PSYCHIATRY", "NEUROPSYCHIATRY")


def build(state: str = "CA") -> int:
    dac = max(glob.glob(str(GHOST / "data" / "raw" / "dac_*" / "DAC_NationalDownloadableFile.csv")))
    nppes = GHOST / "data" / "processed" / f"nppes_{state.lower()}.parquet"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    specs = ", ".join(f"'{s}'" for s in PSYCH_SPECS)
    duckdb.sql(f"""
    COPY (
      WITH dac AS (
        SELECT DISTINCT
          "NPI" AS npi, upper(pri_spec) AS pri_spec, coalesce(upper("Telehlth") = 'Y', false) AS telehealth,
          upper(trim(adr_ln_1)) AS address_1, upper(trim(coalesce(adr_ln_2, ''))) AS address_2,
          upper(trim("City/Town")) AS city, upper("State") AS state, left("ZIP Code", 5) AS zip5,
          adrs_id
        FROM read_csv_auto('{dac}', all_varchar=true)
        WHERE upper("State") = '{state.upper()}'
      ),
      tax AS (SELECT npi, primary_taxonomy FROM '{nppes}' WHERE entity_type = '1')
      SELECT d.*, t.primary_taxonomy,
        CASE WHEN d.pri_spec IN ({specs}) OR t.primary_taxonomy LIKE '2084P08%' THEN 'Psychiatrist'
             ELSE 'Psychiatric NP' END AS prescriber_type
      FROM dac d LEFT JOIN tax t USING (npi)
      WHERE d.pri_spec IN ({specs})
         OR (t.primary_taxonomy LIKE '2084P08%' AND d.pri_spec NOT IN ('NURSE PRACTITIONER'))
         OR (d.pri_spec IN ('NURSE PRACTITIONER', 'CLINICAL NURSE SPECIALIST')
             AND (t.primary_taxonomy = '363LP0808X' OR t.primary_taxonomy LIKE '364SP08%'))
    ) TO '{OUT}' (FORMAT parquet)
    """)
    return duckdb.sql(f"SELECT count(*) FROM '{OUT}'").fetchall()[0][0]


if __name__ == "__main__":
    n = build()
    print(f"{n:,} prescriber-location rows -> {OUT.relative_to(ROOT)}")
    print(duckdb.sql(f"""
      SELECT prescriber_type, count(DISTINCT npi) clinicians, count(*) locations,
             count(DISTINCT address_1 || zip5) unique_addresses,
             round(100*avg(telehealth::INT),1) pct_telehealth
      FROM '{OUT}' GROUP BY 1"""))
