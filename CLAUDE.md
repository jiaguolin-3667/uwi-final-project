# Instructions for Claude (agent working on this repo)

This project was built with Claude Code as a pair programmer. This file is what the agent reads at the start of
every session: the project, the rules it must follow, and how to check its own work. Step-by-step procedures are in
`.claude/skills/`.

## The project in one paragraph

Urban Water Infrastructure Intelligence (ADSP 32030 final project). NYC 311 water and sewer complaints
(2010–today, 45.7 M requests) are processed with Spark into a medallion layout: bronze, silver and gold Parquet.
The water share of all 311 activity is normalised per 2020 NTA, joined with rain from three NOAA gauges, and turned
into a priority score for DEP inspections. Serving data lives in MongoDB Atlas (free M0). A daily cloud loop keeps
it current: Cloud Run poller → GCS → Dataproc Structured Streaming → Atlas. Start with `README.md` and
`CONCLUSIONS.md`.

## Hard rules (never break these)

1. **No secrets anywhere in the repo**, the zip, the slides or the recording: no keys, passwords, tokens or
   connection strings.
   - Never read or print `.env`.
   - The cloud reads the MongoDB URI from Secret Manager (`mongodb-uri`).
   - Mask any output that could contain a URI: `sed -E 's#mongodb(\+srv)?://[^ ]+#<uri>#g'`.
2. **Do not delete any file without the user's explicit permission.** This includes data, logs and leftover
   `*.part` downloads. Ask first and name the file.
3. **Never upgrade or change a billing account.** Cloud work stays inside project `adsp32030-uwi-final`, which has
   a $10 budget alert.
   - Dataproc clusters must be ephemeral: workflow templates only, never a long-lived cluster.
   - After any cloud run, check that `gcloud dataproc clusters list` is empty.
4. **Commit or push only when the user asks.** Never put data in git (`data/` is ignored).
5. **Security settings are the user's.** Ask before changing Atlas network access, IAM or secrets. Prefer the
   narrowest change: one IP, or a temporary entry.
6. The user writes in Chinese; reply in Chinese. Code, comments and repo documents are in English.

## How to check your own work (required before reporting a number)

- **Ask it twice.** Any headline number must come out the same from two engines: Spark vs DuckDB SQL, or SQL vs
  MongoDB MQL. Use `mongo/ask_twice.py`, `queries/run_sql.py` (Q4 compares with Spark) and `queries/run_mql.py`.
  A mismatch is a finding: explain it, never paper over it.
- **Stream equals batch.** After touching `streaming/stream_job.py`, replay the 27 Sep–1 Oct 2023 storm.
  Query Q5 must show diff = 0.
- **Cloud equals local.** After a Dataproc batch, compare the row counts in the driver output with local:
  45,704,122 requests and 1,753,618 water requests. Compare the priority top 10 as well.
- Only state what a command actually printed. If something was not run or not verified, say so.

## Conventions that bite

- Timestamps are `TIMESTAMP_NTZ`: NYC wall-clock time, no offset (`spark/common.py`). The streaming job casts to
  `timestamp_ltz` under a UTC session for watermarks. Don't "fix" this.
- Missing values: pandas turns a missing string into float NaN, and MongoDB would store it. Always `clean()`
  values before writing to Mongo (`mongo/load.py`).
- Atlas M0 limits: 512 MB storage; aggregation sorts get 32 MB of memory with no disk spill. Project early, and
  split work along partition keys (see `queries/run_mql.py` Q6).
- The live stream rewrites revised records in Atlas and adds an `updated` field. Parquet is a snapshot. Compare
  the two only on the snapshot period, without revised records.
- Repeat = same category, same 0.001° cell, within 90 days. Heavy rain = ≥ 1.0 in at the NTA's nearest gauge.
  Priority = residential NTAs (`ntatype = '0'`), last 12 months, weights in `spark/gold.py`.

## Layout and commands

| Path | What |
|---|---|
| `ingest/` | SODA and NOAA downloads |
| `spark/` | bronze, silver, gold |
| `streaming/` | poller and Structured Streaming job |
| `mongo/` | Atlas load, ask twice |
| `eda/` | DuckDB EDA, weight sensitivity |
| `queries/` | Q1–Q7 and their results |
| `cloud/` | infra, deploy scripts, Dataproc workflows, poller image |
| `config/` | descriptor rules, rain gauges |
| `slides/` | deck builder |

```bash
./run.sh <script.py>                   # local: runs inside the conda env "uwi" (Java 17, Python 3.11)
bash cloud/deploy.sh code|dataproc|poller|scheduler|all
gcloud dataproc workflow-templates instantiate uwi-batch --region=us-east1
```

gcloud needs Python 3.10+. `cloud/config.sh` points `CLOUDSDK_PYTHON` at the `uwi` env.
