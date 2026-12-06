# Shared settings for the cloud scripts. No secrets here: the MongoDB URI lives only in Secret Manager.
export PROJECT=adsp32030-uwi-final
export REGION=us-east1
export ZONE=us-east1-b
export BUCKET=gs://adsp32030-uwi-final-data
export SECRET=mongodb-uri
export IMAGE=$REGION-docker.pkg.dev/$PROJECT/uwi/poller:latest
# gcloud needs Python 3.10+; reuse the project env's Python if CLOUDSDK_PYTHON is not set
export CLOUDSDK_PYTHON=${CLOUDSDK_PYTHON:-$(conda info --base 2>/dev/null)/envs/uwi/bin/python}
G=${GCLOUD:-gcloud}
