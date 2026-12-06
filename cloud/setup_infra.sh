#!/usr/bin/env bash
# One-time infrastructure for the cloud run of the pipeline (already applied to the course project).
#   project + $10 budget alert, GCS bucket, Cloud NAT with one static egress IP (the only address
#   MongoDB Atlas allows), Artifact Registry repo. Run from the repo root: bash cloud/setup_infra.sh BILLING_ACCOUNT_ID
set -euo pipefail
source cloud/config.sh
BILLING=$1

$G projects create $PROJECT --name="ADSP32030-UWI-Final"
$G billing projects link $PROJECT --billing-account=$BILLING
$G config set project $PROJECT
$G services enable billingbudgets.googleapis.com run.googleapis.com cloudscheduler.googleapis.com \
  dataproc.googleapis.com storage.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com \
  secretmanager.googleapis.com compute.googleapis.com
$G billing budgets create --billing-project=$PROJECT --billing-account=$BILLING --display-name=uwi-final-cap \
  --budget-amount=10USD --filter-projects=projects/$PROJECT \
  --threshold-rule=percent=0.25 --threshold-rule=percent=0.5 --threshold-rule=percent=0.9 --threshold-rule=percent=1.0

# us-east1 is inside the GCS always-free region list and next to Atlas (AWS us-east-1)
$G storage buckets create $BUCKET --location=$REGION --uniform-bucket-level-access --public-access-prevention

# Private nodes reach Google APIs directly and the internet (PyPI, Socrata, Atlas) through NAT,
# always from one static IP
$G compute networks subnets update default --region=$REGION --enable-private-ip-google-access
$G compute addresses create uwi-egress-ip --region=$REGION
$G compute routers create uwi-router --network=default --region=$REGION
$G compute routers nats create uwi-nat --router=uwi-router --region=$REGION \
  --nat-all-subnet-ip-ranges --nat-external-ip-pool=uwi-egress-ip
$G compute firewall-rules create allow-internal-uwi --network=default --allow=tcp,udp,icmp --source-ranges=10.128.0.0/9
$G artifacts repositories create uwi --repository-format=docker --location=$REGION
echo "Egress IP for the Atlas access list: $($G compute addresses describe uwi-egress-ip --region=$REGION --format='value(address)')"
