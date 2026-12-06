---
name: ask-twice
description: Check a headline number by computing it with two different engines (Spark vs DuckDB SQL, or SQL vs MongoDB MQL) and explain any difference. Use before putting any number in the README, CONCLUSIONS.md, slides or the recording.
---

# Ask it twice

A number is reportable only if two independent implementations agree, or the difference is explained.

1. **Pick the pair.**
   - Spark gold vs DuckDB over the same Parquet: `queries/q4_priority_score.sql` is the model.
   - Parquet vs Atlas: `mongo/ask_twice.py` and `queries/run_mql.py`.
2. **Compare like with like.**
   - Same time window. Parquet is the batch snapshot, ending at `max(created_date)` in silver.
   - Same records. Leave out Atlas docs with an `updated` field (revised by the live stream).
   - Same definitions: rounding before ranking, `quantile_disc` for Spark's `percentile_approx`, residential
     NTAs only.
3. **Run.** `./run.sh queries/run_sql.py`, `./run.sh queries/run_mql.py`, `./run.sh mongo/ask_twice.py`. Atlas
   only accepts listed IPs; ask the user before adding one, and prefer a temporary entry.
4. **Explain differences down to the record level.** Find the differing key, pull both versions and name the
   cause. Past causes:
   - NaN stored in Mongo
   - Rounding ties in percent_rank
   - A record NYC re-categorised after the snapshot
5. Record the verdict, AGREE or DIFFER plus the reason, in the generated results file. Never hand-edit results
   files.

On M0, aggregations that sort more than 32 MB fail. Project to the needed fields, then split the run along the
partition key (category, latitude band of cells). Splitting this way doesn't change the answer.
