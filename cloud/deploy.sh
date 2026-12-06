#!/usr/bin/env bash
# Deploy the pipeline code and schedules to Google Cloud. Safe to re-run.
#   code       spark/*.py, streaming/stream_job.py, config CSVs, GHCN rain file -> $BUCKET/code, /config, /data
#   dataproc   workflow templates uwi-batch (bronze->silver->gold) and uwi-daily (streaming, once)
#   cloud run  job uwi-poller: polls the Socrata API, writes landing JSON into the mounted bucket
#   scheduler  03:00 UTC run the poller, 03:30 UTC run uwi-daily (Socrata refreshes ~02:40 UTC)
# Usage: bash cloud/deploy.sh [code|dataproc|poller|scheduler|all]
set -euo pipefail
cd "$(dirname "$0")/.."
source cloud/config.sh
IMAGE_VERSION=${IMAGE_VERSION:-3.0-debian12}   # Spark 4.0, same major version as the local pipeline
PN=$($G projects describe $PROJECT --format='value(projectNumber)')
SA=$PN-compute@developer.gserviceaccount.com
what=${1:-all}

if [[ $what == code || $what == all ]]; then
  $G storage cp spark/common.py spark/silver.py spark/gold.py spark/bronze.py $BUCKET/code/spark/
  $G storage cp streaming/stream_job.py $BUCKET/code/streaming/
  $G storage cp config/descriptor_rules.csv config/rain_stations.csv $BUCKET/config/
  $G storage cp data/raw/reference/noaa_ghcnd_daily.csv $BUCKET/data/raw/reference/
fi

if [[ $what == dataproc || $what == all ]]; then
  for wf in batch daily; do
    sed -e "s#__BUCKET__#$BUCKET#g" -e "s#__ZONE__#$ZONE#g" -e "s#__IMAGE_VERSION__#$IMAGE_VERSION#g" \
        -e "s#__SECRET__#$SECRET#g" cloud/workflow_$wf.yaml > /tmp/uwi_workflow_$wf.yaml
    $G dataproc workflow-templates import uwi-$wf --region=$REGION --source=/tmp/uwi_workflow_$wf.yaml --quiet
  done
fi

if [[ $what == poller || $what == all ]]; then
  $G builds submit --region=$REGION --config=cloud/cloudbuild_poller.yaml --substitutions=_IMAGE=$IMAGE .
  $G run jobs deploy uwi-poller --region=$REGION --image=$IMAGE --task-timeout=900 --max-retries=1 \
    --memory=1Gi --cpu=1 --service-account=$SA \
    --add-volume=name=uwi,type=cloud-storage,bucket=${BUCKET#gs://} --add-volume-mount=volume=uwi,mount-path=/mnt/uwi
fi

if [[ $what == scheduler || $what == all ]]; then
  run_url=https://run.googleapis.com/v2/projects/$PROJECT/locations/$REGION/jobs/uwi-poller:run
  wf_url=https://dataproc.googleapis.com/v1/projects/$PROJECT/regions/$REGION/workflowTemplates/uwi-daily:instantiate
  for job in "uwi-poll-daily|0 3 * * *|$run_url" "uwi-stream-daily|30 3 * * *|$wf_url"; do
    IFS='|' read -r name cron url <<< "$job"
    verb=create; $G scheduler jobs describe $name --location=$REGION >/dev/null 2>&1 && verb=update
    $G scheduler jobs $verb http $name --location=$REGION --schedule="$cron" --time-zone=Etc/UTC \
      --uri="$url" --http-method=POST --oauth-service-account-email=$SA \
      --oauth-token-scope=https://www.googleapis.com/auth/cloud-platform
  done
fi
