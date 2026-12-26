# Decision log

Every fork in the road gets a short note here: what was chosen, what wasn't, and why.

| # | Decision | Choice | Why |
|---|----------|--------|-----|
| 1 | Question | Where in California can't residents reach a mental health prescriber who takes Medicare? | Builds on Ghost Networks' provider data; access, not just accuracy. |
| 2 | Providers | Prescribers: psychiatrists + psychiatric nurse practitioners listed in Medicare | They manage medication, the scarcest mental health service. Psychiatrist = Medicare specialty Psychiatry/Geriatric/Neuropsychiatry or NUCC 2084P08*; psych NP = NP/CNS with NUCC 363LP0808X or 364SP08*. |
| 3 | "Within reach" | Real drive time by road (OSRM, car profile, OpenStreetMap CA extract) | Straight-line distance badly understates trips in mountains and rural areas, exactly where deserts are. |
| 4 | Origins | Census 2020 tract population-weighted centers (9,129 tracts) | Where people actually live inside each tract, rather than its geographic middle. |
| 5 | Destinations | Medicare practice addresses, geocoded with the Census batch geocoder; 8% unmatched fall back to ZIP center | Free, official geocoder; only public business addresses are sent. Fallbacks are flagged. |
| 6 | Counting | Distinct prescribers (by NPI), using each one's nearest practice point | A clinician listed at 3 sites is one person, not three. |
| 7 | Supply measure | Two-step floating catchment area (2SFCA) | Standard accessibility measure in health-geography research: accounts for everyone competing for the same prescribers. |
| 8 | Desert | Zero prescribers within the selected drive time (ghost-adjusted view: fewer than one expected real prescriber) | Simple, interpretable; the slider lets the reader choose the drive time. |
| 9 | Drive-time limits | 10, 15, 20, 30, 45, 60, 75, 90, 110, 120 min | Includes the CMS Medicare Advantage psychiatry time standards (20/45/60/75/110 min by county type). |
| 10 | Ghost adjustment | Discount each listing by the chance its Medicare address isn't a usable office: type mismatch rate × share of verified behavioral-health mismatches where Medicare's address was wrong or a telehealth HQ (14/32 = 44%, CI 28–61%) | Ties to Ghost Networks; ≈23% of psychiatrist and 25% of psych NP listings, range ~15–35%. Shown as a separate view, never mixed into the main numbers. |
| 11 | Shortage areas | HRSA mental health HPSAs, status Designated or Proposed for Withdrawal, geographic and population designations | Compares this map to the federal government's own shortage designations. |
| 12 | Display | Pixel grid (~3.5 km cells) painted from tract results; county scorecards; no individual providers shown | Matches the site's style; aggregate-only, same privacy rule as Ghost Networks. |
