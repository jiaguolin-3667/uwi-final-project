# Urban Water Infrastructure Intelligence

ADSP 32030 final project (Jiaguo Lin).

**Findings: [CONCLUSIONS.md](CONCLUSIONS.md)** · Queries: [queries/](queries/) · Working with Claude: [CLAUDE.md](CLAUDE.md) and [.claude/skills/](.claude/skills/)

**Question.** Which NYC neighbourhoods (2020 NTAs) should DEP inspect first for water and sewer problems? Complaint volume is normalised by all 311 activity in each area, and the ranking is kept current as new requests and storms arrive.

## Architecture

```mermaid
flowchart TB
  subgraph SRC["1. Sources"]
    direction LR
    S311["NYC 311 via SODA API<br/>2010 to today, 45.7 M requests"]
    SREF["NYC Open Data<br/>NTA polygons, hydrants, catch basins"]
    SNOAA["NOAA GHCN-Daily<br/>Central Park, JFK, LaGuardia"]
    S311 ~~~ SREF ~~~ SNOAA
  end

  subgraph LOOP["2. Daily loop on Google Cloud, started by Cloud Scheduler"]
    direction LR
    RUN["03:00 UTC: Cloud Run job uwi-poller<br/>311 requests changed since the watermark"]
    STREAM["03:30 UTC: Dataproc uwi-daily, ephemeral<br/>Spark Structured Streaming: 1-day windows,<br/>2-day watermark, dedupe, alerts"]
    RUN -- "landing JSON in GCS" --> STREAM
  end

  subgraph LAKE["3. Cloud Storage data lake, Parquet"]
    direction LR
    BRONZE["bronze<br/>typed 311 rows"]
    BATCH["Dataproc uwi-batch<br/>ephemeral 3-node cluster"]
    SILVER["silver<br/>water fact, NTA lookup"]
    GOLD["gold<br/>NTA x month, rain by gauge,<br/>priority score"]
    BRONZE --> BATCH --> SILVER --> GOLD
  end

  subgraph SERVE["4. Serving: MongoDB Atlas M0"]
    direction LR
    WR["water_requests<br/>since 2020, 2dsphere index"]
    NTA["nta<br/>priority score per NTA"]
    LIVE["nta_daily_live<br/>live windows and alerts"]
    WR ~~~ NTA ~~~ LIVE
  end

  subgraph ANA["5. Analysis and checks"]
    direction LR
    DUCK["DuckDB SQL<br/>EDA, Q1 to Q5, sensitivity"]
    MQL["MQL<br/>Q6 setWindowFields, Q7 geoNear"]
    TWICE["Ask it twice<br/>Spark vs SQL vs MQL"]
    CONC["CONCLUSIONS.md<br/>where DEP inspects first"]
    DUCK --> TWICE
    MQL --> TWICE
    TWICE --> CONC
  end

  SEC["Secret Manager: MongoDB URI<br/>Cloud NAT: one static IP on the Atlas list"]

  SRC -- "history, built once" --> LAKE
  SRC -- "daily changes" --> LOOP
  LOOP -- "stream Parquet and checkpoints" --> LAKE
  LOOP -- "upserts" --> SERVE
  LAKE -- "mongo/load.py" --> SERVE
  LAKE --> ANA
  SERVE --> ANA
  SEC -.-> LOOP
```

Three course platforms do the work:
- **Spark** on Dataproc, in batch and as Structured Streaming.
- **MongoDB Atlas** serves the data.
- **DuckDB** runs the SQL analysis.

Google Cloud provides storage, scheduling, Cloud Run, secrets and networking. Clusters exist only while a workflow
runs.

Bronze was built once from the 31 GB of monthly CSV pulls (`spark/bronze.py`) and uploaded to GCS. From there,
`uwi-batch` rebuilds silver and gold in the cloud, and the daily loop adds new and changed requests.

## Pipeline

| Step | Code | Output |
|---|---|---|
| Download 311 history (2010 to now, monthly SODA pulls, count-checked) | `ingest/download_history.py` | `data/raw/311/*.csv` (31.3 GB) |
| Download reference data (NTA polygons, hydrants, catch basins, NOAA GHCN-Daily rain for 3 stations) | `ingest/download_reference.py` | `data/raw/reference/` |
| Raw → typed Parquet | `spark/bronze.py` | `data/bronze/service_requests` |
| Water fact table, dimensions, NTA lookup | `spark/silver.py` | `data/silver/*` |
| NTA × month aggregates, rain by nearest station, priority v0 | `spark/gold.py` | `data/gold/*` |
| Priority weight sensitivity (top 10 stability) | `eda/sensitivity.py` | `eda/sensitivity.md` |
| EDA with DuckDB | `eda/eda.py` | `eda/eda_results.md`, `eda/figures/` |
| Load serving collections into MongoDB Atlas | `mongo/load.py` | `water_requests`, `nta` |
| Same numbers from SQL and MQL | `mongo/ask_twice.py` | `eda/ask_twice.md` |
| Poll changes (live) or replay a storm | `streaming/poller.py` | `data/landing/*.json` |
| Spark Structured Streaming | `streaming/stream_job.py` | `data/stream/*`, Atlas `nta_daily_live` |
| Q1–Q7: hard queries in SQL and MQL, each checked against a second engine | `queries/run_sql.py`, `queries/run_mql.py` | `queries/RESULTS_SQL.md`, `queries/RESULTS_MQL.md` |
| Check-in slides | `slides/build_deck.py` | `slides/UWI_checkin.pptx` |
| Final presentation deck | `slides/build_final.py` | `slides/UWI_final.pptx`, `slides/UWI_final.pdf` |

## How to run

You need conda, about 40 GB of free disk and a free MongoDB Atlas cluster (M0).

```bash
conda create -n uwi -c conda-forge python=3.11 openjdk=17 pyspark=4.0 duckdb shapely pandas pyarrow pymongo requests matplotlib tabulate python-pptx
cp .env.example .env          # fill in MONGODB_URI yourself; .env is git-ignored
./run.sh ingest/download_history.py && ./run.sh ingest/download_reference.py
./run.sh spark/bronze.py && ./run.sh spark/silver.py && ./run.sh spark/gold.py
./run.sh eda/eda.py
./run.sh mongo/load.py && ./run.sh mongo/ask_twice.py
./run.sh eda/sensitivity.py && ./run.sh queries/run_sql.py && ./run.sh queries/run_mql.py
./run.sh streaming/poller.py replay --start 2023-09-27 --end 2023-10-01   # or: poller.py live
./run.sh streaming/stream_job.py --once
```

`run.sh` runs a script inside the `uwi` env, using its Java 17 and its Python. No data, keys or connection strings are committed (see `.gitignore`).

## Running in Google Cloud

The same code runs in project `adsp32030-uwi-final` (region us-east1); only paths change (`UWI_DATA=gs://...`).

| Piece | Service | What it does |
|---|---|---|
| `uwi-poller` | Cloud Run job, triggered 03:00 UTC by Cloud Scheduler | `streaming/poller.py live`; the GCS bucket is mounted at `/mnt/uwi`, so landing files and the watermark go straight to `gs://…/data/landing` and `/state` |
| `uwi-daily` | Dataproc workflow template, triggered 03:30 UTC by Cloud Scheduler | ephemeral single-node cluster runs `streaming/stream_job.py --once` (Structured Streaming, `availableNow`, checkpoints in GCS), writes Parquet to GCS and upserts MongoDB Atlas, then the cluster is deleted |
| `uwi-batch` | Dataproc workflow template, on demand | ephemeral 3-node cluster runs silver → gold over the full 45.7 M-row history in GCS (about 7 minutes) |
| Secrets | Secret Manager `mongodb-uri` | read at run time by the cluster service account; never in code or config |
| Network | Cloud NAT with one static IP | private nodes reach Socrata, PyPI and Atlas from a single address, the only one on the Atlas access list |

```bash
bash cloud/setup_infra.sh BILLING_ACCOUNT_ID   # one time: project, budget alert, bucket, NAT, registry
bash cloud/deploy.sh all                       # code to GCS, workflow templates, poller image + job, schedules
gcloud dataproc workflow-templates instantiate uwi-batch --region=us-east1
```

Cost control: a $10 budget alert on the project, clusters exist only while a workflow runs, the bucket sits in a
free-tier region.

## Working with Claude

The code was written with Claude Code as a pair programmer. [CLAUDE.md](CLAUDE.md) holds the agent's standing
rules:
- no secrets in the repo, and never reading `.env`
- no deleting files without permission
- no billing changes, and ephemeral clusters only
- every headline number verified by a second engine before it is reported

[.claude/skills/](.claude/skills/) holds the repeatable procedures:
- running the pipeline in the cloud
- "ask it twice"
- refreshing the findings after gold changes
