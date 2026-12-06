---
name: cloud-pipeline-run
description: Deploy code changes to Google Cloud and run the batch or daily streaming pipeline on Dataproc, then verify the run and confirm nothing is left running. Use after editing spark/ or streaming/ code, or when asked to rerun the pipeline in the cloud.
---

# Run the pipeline in Google Cloud

Project `adsp32030-uwi-final`, region `us-east1`, bucket `gs://adsp32030-uwi-final-data`. Never change billing.

1. **Upload code and templates.** Run `bash cloud/deploy.sh code`, then `bash cloud/deploy.sh dataproc`. Re-run
   `bash cloud/deploy.sh poller` only if `streaming/poller.py` changed.
2. **Run.**
   - Batch: `gcloud dataproc workflow-templates instantiate uwi-batch --region=us-east1`. It takes about 7 min:
     cluster start, silver, gold, cluster delete. Run it in the background and wait for it to finish.
   - Daily stream: `gcloud run jobs execute uwi-poller --region=us-east1 --wait`, then instantiate `uwi-daily`.
3. **Verify** (`gcloud dataproc jobs describe <id> --format='value(driverOutputResourceUri)'`, then
   `gcloud storage cat "<uri>*"`).
   - silver: `request_nta rows: 45704122` and `fact_water_request rows: 1753618`, while the input is unchanged
   - gold: same top 10 as the local `./run.sh spark/gold.py`
   - stream: `MongoDB sink: on`; upserted count equals the poller's landing line count
4. **Leave nothing running.** `gcloud dataproc clusters list --region=us-east1` must be empty or show
   `DELETING`. Scheduler jobs `uwi-poll-daily` (03:00 UTC) and `uwi-stream-daily` (03:30 UTC) stay enabled.

If a job fails, read the driver output before changing anything. Common causes:
- The Atlas access list is missing the NAT IP.
- The secret is missing (`gcloud secrets list`).
- A pip package failed (`dataproc:pip.packages` in `cloud/workflow_*.yaml`).
