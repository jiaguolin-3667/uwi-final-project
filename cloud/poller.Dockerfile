# Cloud Run job image for the live poller (standard library only). The GCS bucket is mounted at
# /mnt/uwi, so the poller writes landing files and its watermark exactly as it does on a laptop.
FROM python:3.11-slim
WORKDIR /app
COPY streaming/poller.py streaming/poller.py
ENV UWI_DATA=/mnt/uwi/data PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "streaming/poller.py"]
CMD ["live"]
