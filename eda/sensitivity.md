# Priority weights: how stable is the top 10?

Baseline weights (rate / repeat / severe / slow / rain): 0.35 / 0.25 / 0.20 / 0.10 / 0.10. 197 residential NTAs, last 12 months.

## Scenarios

| Scenario | Weights (rate / repeat / severe / slow / rain) | Baseline top 10 kept |
|---|---|---|
| rate x0.5 | 0.21 / 0.30 / 0.24 / 0.12 / 0.12 | 8 of 10 |
| rate x1.5 | 0.45 / 0.21 / 0.17 / 0.09 / 0.09 | 9 of 10 |
| repeat x0.5 | 0.40 / 0.14 / 0.23 / 0.11 / 0.11 | 6 of 10 |
| repeat x1.5 | 0.31 / 0.33 / 0.18 / 0.09 / 0.09 | 8 of 10 |
| severe x0.5 | 0.39 / 0.28 / 0.11 / 0.11 / 0.11 | 9 of 10 |
| severe x1.5 | 0.32 / 0.23 / 0.27 / 0.09 / 0.09 | 9 of 10 |
| slow x0.5 | 0.37 / 0.26 / 0.21 / 0.05 / 0.11 | 8 of 10 |
| slow x1.5 | 0.33 / 0.24 / 0.19 / 0.14 / 0.10 | 8 of 10 |
| rain x0.5 | 0.37 / 0.26 / 0.21 / 0.11 / 0.05 | 9 of 10 |
| rain x1.5 | 0.33 / 0.24 / 0.19 / 0.10 / 0.14 | 9 of 10 |
| without rate | 0.00 / 0.38 / 0.31 / 0.15 / 0.15 | 3 of 10 |
| without repeat | 0.47 / 0.00 / 0.27 / 0.13 / 0.13 | 5 of 10 |
| without severe | 0.44 / 0.31 / 0.00 / 0.13 / 0.13 | 5 of 10 |
| without slow | 0.39 / 0.28 / 0.22 / 0.00 / 0.11 | 8 of 10 |
| without rain | 0.39 / 0.28 / 0.22 / 0.11 / 0.00 | 7 of 10 |
| equal weights | 0.20 / 0.20 / 0.20 / 0.20 / 0.20 | 3 of 10 |

## 2,000 random weight vectors (Dirichlet, concentration 20)

Baseline top 10 kept: median 7, 5th percentile 4, minimum 1. In 28% of draws at least 8 of the 10 stay.

1 NTAs are in the top 10 in at least 90 % of draws: Todt Hill-Emerson Hill-Lighthouse Hill-Manor Heights (99%).

| NTA | Borough | Baseline rank | Score | In top 10 (share of draws) |
|---|---|---|---|---|
| Todt Hill-Emerson Hill-Lighthouse Hill-Manor Heights | Staten Island | 1 | 80.2 | 98.6% |
| Marine Park-Mill Basin-Bergen Beach | Brooklyn | 2 | 75.2 | 85.9% |
| Springfield Gardens (North)-Rochdale Village | Queens | 4 | 74.0 | 72.4% |
| Canarsie | Brooklyn | 5 | 73.2 | 70.3% |
| Madison | Brooklyn | 3 | 74.4 | 68.9% |
| Bushwick (East) | Brooklyn | 7 | 71.8 | 53.7% |
| Jamaica Estates-Holliswood | Queens | 6 | 71.9 | 52.5% |
| Park Slope | Brooklyn | 8 | 71.8 | 52.5% |
| Howard Beach-Lindenwood | Queens | 10 | 71.0 | 48.4% |
| Rosedale | Queens | 11 | 70.8 | 46.4% |
| South Richmond Hill | Queens | 9 | 71.3 | 41.9% |
| Richmond Hill | Queens | 13 | 69.6 | 25.4% |
| Elmhurst | Queens | 16 | 68.6 | 24.6% |
| Ozone Park | Queens | 15 | 68.7 | 22.8% |
| Oakwood-Richmondtown | Staten Island | 20 | 67.1 | 20.9% |
| Windsor Terrace-South Slope | Brooklyn | 14 | 68.8 | 20.2% |
| Long Island City-Hunters Point | Queens | 25 | 66.0 | 19.3% |
| Soundview-Bruckner-Bronx River | Bronx | 32 | 64.3 | 19.1% |
| Woodside | Queens | 12 | 69.9 | 17.8% |
| Bushwick (West) | Brooklyn | 30 | 64.4 | 16.2% |

![top 10 frequency](figures/sensitivity_top10.png)
