# Mental Health Deserts

**How far do Californians have to drive to reach a psychiatrist or psychiatric nurse practitioner who takes Medicare?**

**Interactive map:** https://krishshreerampandey-tech.github.io/projects/mental-health-deserts/

## Findings (December 2026 data)

- The median Californian is about **4 minutes** from the nearest Medicare prescriber, but **526,287 people (1.3%) have none within a 30-minute drive** and 73,907 have none within an hour.
- **Fresno (63,303) and Kern (57,925)** have the most residents without a prescriber in 30 minutes. Competition-adjusted access ranges from **1.6 per 100k in Merced** to **31.3 in San Francisco**.
- **Psychiatric NPs are the only prescriber in reach for about 287,000 people.** Counting psychiatrists alone, the 30-minute desert grows to 812,818.
- **Only 43%** of people in a 30-minute desert live in a federal mental health shortage area (HRSA HPSA).
- Discounting listings by the error rates from [Ghost Networks](https://github.com/krishshreerampandey-tech/ghost-networks) grows the 30-minute desert by about **63%, to ~860,000** (a sensitivity check, not a precise count).

## Method

| Step | Detail |
|---|---|
| Prescribers | Medicare Doctors & Clinicians file: psychiatry specialties + psychiatric NP taxonomies (4,287 psychiatrists, 2,030 NPs, 2,616 locations) |
| Geocoding | US Census batch geocoder (92% exact, rest at ZIP center). Only addresses are sent. |
| Population | 9,129 census tracts, 2020 population-weighted centers |
| Drive times | OSRM on the OpenStreetMap California extract, ~24M tract-to-location routes, free-flow speeds |
| Access | Two-step floating catchment area (2SFCA) at 10 drive-time limits |
| Shortage areas | HRSA mental health HPSAs (designated or proposed for withdrawal) |
| Ghost adjustment | Share of verified Medicare address mismatches that were unusable offices, from Ghost Networks' sample |

Decisions and their reasons are logged in [`docs/decisions/README.md`](docs/decisions/README.md).

## Reproduce

```bash
uv sync
uv run python -m mh_deserts.providers     # needs NPPES + Medicare files (see ghost-networks)
uv run python -m mh_deserts.geocode
uv run python -m mh_deserts.geography
# build OSRM from california-latest.osm.pbf, then run osrm-routed on port 5055
uv run python -m mh_deserts.routing
uv run python -m mh_deserts.access
uv run python -m mh_deserts.build_web
uv run pytest
```

## Limitations

Medicare-listed prescribers only; a listing doesn't mean a clinician takes new patients. Out-of-state providers near the border aren't counted. Free-flow drive times understate real trips. No individual provider is shown anywhere in the outputs.

Data: CMS, NPPES, US Census Bureau, HRSA (public domain); © OpenStreetMap contributors (ODbL).
