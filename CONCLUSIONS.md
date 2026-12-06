# Conclusions: where should DEP inspect first?

**Opening question.** Which NYC neighbourhoods (2020 NTAs) should the Department of Environmental Protection
inspect first for water and sewer problems? The answer had to be fair to small and quiet neighbourhoods and stay
current as new complaints and storms arrive.

**Short answer.** Start with **Todt Hill (Staten Island)** and **Marine Park–Mill Basin–Bergen Beach
(Brooklyn)**. They lead under almost any weighting. Next come **Springfield Gardens North (Queens), Canarsie and
Madison (Brooklyn)**. For Madison, the first stop is one block where sewer backups keep coming back. Treat the rest
of the top 10 as a watch list, not a fixed order. Hydrant complaints are a separate, mostly operational issue and
should be routed separately from pipe and sewer work.

All numbers below come from scripts in this repo. Data covers NYC 311 from 2010-01-01 to 2026-11-09 (45.7 M
requests, 1.75 M of them water-related) and NOAA GHCN-Daily rainfall to 2026-12-01.

## 1. Raw complaint counts point at the wrong places

Busy neighbourhoods file more 311 requests of every kind. Dividing water complaints by all 311 requests in the
same area changes the picture completely. Source: [Q1](queries/RESULTS_SQL.md).

| NTA | Raw rank | Rank per 1,000 requests | Water share |
|---|---|---|---|
| Todt Hill–Emerson Hill (SI) | 46 | **1** | 85.8 per 1,000 |
| Oakwood–Richmondtown (SI) | 91 | 2 | 83.9 |
| Jamaica Estates–Holliswood (QN) | 73 | 3 | 81.9 |
| Cambria Heights (QN) | 98 | 4 | 81.5 |
| Bay Terrace–Clearview (QN) | 161 | 10 | 72.1 |

Residential NTAs since 2020. Lower-density Staten Island and eastern Queens neighbourhoods rise to the top. They are
easy to miss when ranking by volume.

## 2. Heavy rain triples storm complaints, and the effect is local

- On days with at least 1 inch of rain (230 days at Central Park since 2010), the city logs **312 storm-related
  requests** (flooding, sewer backup, drainage). That compares with **71 on dry days** and 103 on other rainy
  days. Two days later the count is still 120.
- The worst case is 29 Sep 2023: 5.48 in at Central Park and 8.05 in at JFK. Storm requests went from 112 the day
  before to 4,318.
- Each NTA is measured against its nearest gauge (Central Park, JFK or LaGuardia). The most rain-sensitive areas
  are **Gravesend West, Flatbush West, Borough Park, Springfield Gardens South, New Dorp–Midland Beach and Howard
  Beach**. On a heavy-rain day each gets 7–9× its dry-day level of storm requests. They are mostly low-lying
  southern Brooklyn, southeast Queens and the Staten Island shore. Source: [Q3](queries/RESULTS_SQL.md).
- Fixing the check-in's rain data gap kept this finding. GHCN-Daily agrees with the old hourly LCD feed on 95.7 %
  of days (r = 0.91), and it adds 15 months of data and two more gauges.

## 3. Problems come back to the same blocks

A repeat is the same kind of problem, in the same ~100 m grid cell, within 90 days of the previous request.

- **49 % of water requests in the last 12 months were repeats.** By category: hydrants 69 %, supply failure 49 %,
  leaks 42 %, sewer backup 37 %, flooding 36 %.
- Some locations never really get fixed ([Q2](queries/RESULTS_SQL.md)):
  - A sewer-backup chain in **Madison, Brooklyn**: 208 requests in one cell, Jun–Oct 2026.
  - A hydrant cell in **Pomonok, Queens**: 661 requests, Dec 2022–Oct 2026.
  - Water-quality chains in **Inwood** and **East Harlem**.
- The repeat logic was checked in MongoDB with `$setWindowFields`
  ([Q6](queries/RESULTS_MQL.md)). It matches Spark on 122,776 requests and 60,626 of 60,627 repeats. The single
  difference is a record NYC re-categorised after the batch snapshot. Atlas holds the newer version because the live
  stream updated it.
- Within 150 m of the Pomonok hot spot, 160 of 167 requests are hydrant complaints and almost none are sewer or
  flooding ([Q7](queries/RESULTS_MQL.md)). Hydrant repeats look like an operational problem (opened or tampered
  hydrants), not failing pipes. That is why they should be routed separately.

## 4. The priority list, and how much to trust it

The priority score is a weighted sum of five percentile ranks over the last 12 months:

| Component | Weight |
|---|---|
| Water requests per 1,000 of all 311 requests | 0.35 |
| Repeat share | 0.25 |
| Severe share | 0.20 |
| Slow closing | 0.10 |
| Rain sensitivity | 0.10 |

Spark (`gold.priority_v0`) and SQL ([Q4](queries/RESULTS_SQL.md)) produce identical scores for all 197
residential NTAs.

The weights are a judgement call, so we perturbed them. We tested 2,000 random weightings around the chosen ones,
dropped each component in turn, and tried equal weights. Source: [eda/sensitivity.md](eda/sensitivity.md).

| Tier | NTA | Score | In top 10 under random weights |
|---|---|---|---|
| **1: inspect now** | Todt Hill–Emerson Hill (SI) | 80.2 | 99 % |
| | Marine Park–Mill Basin–Bergen Beach (BK) | 75.2 | 86 % |
| **2: next** | Springfield Gardens North–Rochdale (QN) | 74.0 | 72 % |
| | Canarsie (BK) | 73.2 | 70 % |
| | Madison (BK) | 74.4 | 69 % |
| **3: watch list** | Bushwick East, Jamaica Estates, Park Slope, Howard Beach, Rosedale, South Richmond Hill | 70.8–71.9 | 42–54 % |

- **Stable at the top.** Halving or raising any single weight by 50 % keeps 6–9 of the top 10.
- **Order not stable below tier 2.** Places 6–10 trade with places 11–15 about half the time. Dropping the
  normalisation (the rate component) keeps only 3 of the 10, which shows that normalisation is what drives the
  ranking.
- **For DEP:** tiers are a defensible way to plan. A strict 1–10 order is not.

## 5. The system that produces this

The ranking stays current without a laptop. Each day, a Cloud Run job polls the NYC Open Data API for changed
requests. Next, a Dataproc cluster runs Spark Structured Streaming over them and upserts the results into MongoDB
Atlas. The cluster is then deleted. A second Dataproc workflow rebuilds silver and gold from the full history in
about 7 minutes. Setup and run instructions are in the [README](README.md#running-in-google-cloud).

Every key number is computed twice, and each mismatch exposed something real:

| Check | What it compared | What the mismatch exposed |
|---|---|---|
| Ask it twice ([eda/ask_twice.md](eda/ask_twice.md)) | Parquet (SQL) vs Atlas (MQL) | NaN values stored in Atlas (check-in) |
| Q4 | Spark vs SQL priority score | Rounding before ranking, and how the median is taken |
| Q6 | Spark vs MQL repeat detection | 5,524 records NYC revised after the snapshot |
| Q5 | Streaming vs batch, 2023 storm replay | No mismatch: identical day by day |

## Limits and next steps

- **311 measures reports, not failures.** Neighbourhoods that report less may be under-served. The normalisation
  adjusts for overall reporting habits, but it can't see problems nobody reports. The obvious next step is to join
  DEP work orders or main-break records.
- **Three gauges for a whole city.** Staten Island has no airport gauge and uses Central Park. Adding CoCoRaHS
  volunteer gauges, or radar rainfall, would sharpen Section 2.
- **Hand-set weights.** The tiers are robust, but a fitted model would replace judgement with evidence. For
  example, the weights could be fitted to predict next quarter's severe complaints.
- **Hydrants dominate repeats.** A version of the score without hydrant complaints would focus purely on pipes and
  sewers.
