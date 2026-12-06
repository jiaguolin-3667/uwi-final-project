"""Spark Structured Streaming job over the landing folder written by streaming/poller.py.

Two streaming queries:
  requests   each micro-batch: keep the newest version of every unique_key, categorise, add the NTA,
             append to data/stream/requests (Parquet) and upsert into MongoDB water_requests
  nta_daily  event-time windows (1 day) per NTA and category, with a 2-day watermark; each request is
             counted once (dropDuplicatesWithinWatermark) and only if it arrives within 2 days of creation;
             output mode update,
             written to data/stream/nta_daily and MongoDB nta_daily_live, with an alert flag when a day
             reaches 3x the area's historical daily average for that category

Usage: ./run.sh streaming/stream_job.py [--once] [--files-per-trigger N]
  --once   process everything that has landed, then stop (Trigger.AvailableNow) - the cheap daily mode
MongoDB is used only when MONGODB_URI is set (in .env or the environment); otherwise Parquet only.
"""
import argparse
import os

import pandas as pd
import shapely
from pyspark.sql import Window
from pyspark.sql import functions as F
from pyspark.sql.types import StringType, StructField, StructType

import silver
from common import DATA, SILVER, spark_session

LANDING = os.environ.get("UWI_LANDING", f"{DATA}/landing")
OUT = os.environ.get("UWI_STREAM_OUT", f"{DATA}/stream")
CKPT = os.environ.get("UWI_CHECKPOINTS", f"{DATA}/checkpoints")
FIELDS = ["unique_key", "created_date", "closed_date", "agency", "complaint_type", "descriptor", "status",
          "borough", "incident_zip", "latitude", "longitude", "open_data_channel_type",
          "resolution_description", "resolution_action_updated_date", "updated_at"]
SCHEMA = StructType([StructField(c, StringType()) for c in FIELDS])
ALERT_FACTOR, ALERT_MIN = 3.0, 3
LATE_DAYS = 2  # watermark: how late (days) a new request may arrive and still be counted


def load_env():
    if os.path.exists(".env"):
        for line in open(".env"):
            k, _, v = line.strip().partition("=")
            if k and v and not k.startswith("#"):
                os.environ.setdefault(k, v)


def mongo_db():
    uri = os.environ.get("MONGODB_URI")
    secret = os.environ.get("UWI_MONGO_SECRET")
    if not uri and secret:
        # In the cloud the URI lives in Secret Manager; read it with the node's service account, never print it
        import subprocess
        uri = subprocess.run(["gcloud", "secrets", "versions", "access", "latest", f"--secret={secret}"],
                             check=True, capture_output=True, text=True).stdout.strip()
    if not uri or "<db_password>" in uri:
        return None
    from pymongo import MongoClient
    return MongoClient(uri)[os.environ.get("MONGODB_DB", "uwi")]


def with_nta(codes, wkbs):
    """mapInPandas: pass every column through and add nta2020 (point-in-polygon)."""
    def fn(batches):
        tree = shapely.STRtree(shapely.from_wkb(wkbs))
        for b in batches:
            nta = pd.Series([None] * len(b), index=b.index, dtype=object)
            ok = b["latitude"].between(silver.LAT_MIN, silver.LAT_MAX) & \
                b["longitude"].between(silver.LON_MIN, silver.LON_MAX)
            if ok.any():
                sub = b[ok]
                pi, ti = tree.query(shapely.points(sub["longitude"].to_numpy(), sub["latitude"].to_numpy()),
                                    predicate="within")
                nta.loc[sub.index[pi]] = [codes[i] for i in ti]
            yield b.assign(nta2020=nta)
    return fn


def upsert(db, coll, rows, keys):
    from pymongo import UpdateOne
    if db is None or not rows:
        return
    db[coll].bulk_write([UpdateOne({k: r[k] for k in keys}, {"$set": r}, upsert=True) for r in rows],
                        ordered=False)


def main(once: bool, files_per_trigger: int):
    load_env()
    # Timestamps are TIMESTAMP_NTZ (NYC wall-clock, see spark/common.py), but watermarks need TIMESTAMP.
    # With a UTC session, casting NTZ -> TIMESTAMP keeps the wall-clock value, so the 1-day windows
    # still start at NYC local midnight.
    spark = spark_session("uwi-stream")
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    codes, wkbs, _ = silver.load_ntas()
    cat, sev = silver.categorize(silver.load_rules())
    db = mongo_db()
    print("MongoDB sink:", "on" if db is not None else "off (MONGODB_URI not set) - Parquet only")

    # Historical daily average per NTA x category (2020 onward), the alert reference
    hist = spark.read.parquet(SILVER + "/fact_water_request").where("year >= 2020 and nta2020 is not null")
    n_days = hist.select(F.countDistinct(F.to_date("created_date"))).first()[0] or 1
    hist_avg = F.broadcast(hist.groupBy("nta2020", "category")
                           .agg((F.count("*") / F.lit(n_days)).alias("hist_daily_avg")))

    events = (
        spark.readStream.schema(SCHEMA).option("maxFilesPerTrigger", files_per_trigger).json(LANDING)
        .withColumn("unique_key", F.col("unique_key").cast("long"))
        .withColumn("latitude", F.col("latitude").cast("double"))
        .withColumn("longitude", F.col("longitude").cast("double"))
        .withColumn("created_ts", F.try_to_timestamp("created_date"))
        .withColumn("closed_ts", F.try_to_timestamp("closed_date"))
        .withColumn("updated_ts", F.try_to_timestamp(F.regexp_replace("updated_at", "Z$", "")))
        .withColumn("category", cat).withColumn("severity", sev)
    )
    # Build a new StructType: schema.add() would mutate the DataFrame's own schema object
    out_schema = StructType(events.schema.fields + [StructField("nta2020", StringType())])
    events = events.mapInPandas(with_nta(codes, wkbs), schema=out_schema)

    def write_requests(batch, batch_id):
        newest = Window.partitionBy("unique_key").orderBy(F.col("updated_ts").desc_nulls_last())
        df = (batch.withColumn("_rn", F.row_number().over(newest)).where("_rn = 1").drop("_rn")
              .withColumn("batch_id", F.lit(batch_id)))
        df.write.mode("append").parquet(OUT + "/requests")
        if db is not None:
            # Same document shape as mongo/load.py (_id = unique_key), so a live update replaces the
            # loaded document instead of adding a second one
            hours = F.round(F.timestamp_diff("SECOND", "created_ts", "closed_ts") / 3600.0, 2)
            pdf = (df.withColumn("hours_to_close", hours)
                   .withColumn("close_flag", F.when(F.col("closed_ts").isNull(), "open")
                               .when(hours < 0, "negative").when(hours > 24 * 365, "over_1y").otherwise("ok"))
                   .select(F.col("unique_key").alias("_id"), F.col("created_ts").alias("created"),
                           F.col("closed_ts").alias("closed"), F.col("updated_ts").alias("updated"),
                           "hours_to_close", "close_flag", "category", "severity", "complaint_type",
                           "descriptor", "status", "borough", F.col("incident_zip").alias("zip"),
                           "nta2020", "latitude", "longitude").toPandas())
            rows = []
            for r in pdf.to_dict("records"):
                lat, lon = r.pop("latitude"), r.pop("longitude")
                doc = {k: (v.to_pydatetime() if hasattr(v, "to_pydatetime") else v)
                       for k, v in r.items() if not pd.isna(v)}
                if pd.notna(lat) and pd.notna(lon):
                    doc["location"] = {"type": "Point", "coordinates": [float(lon), float(lat)]}
                doc["_id"], doc["severity"] = int(doc["_id"]), int(doc["severity"])
                rows.append(doc)
            upsert(db, "water_requests", rows, ["_id"])
        print(f"[requests batch {batch_id}] {df.count():,} requests upserted", flush=True)

    def write_daily(batch, batch_id):
        df = (batch.select(F.col("window.start").cast("date").alias("day"), "nta2020", "category",
                           "requests", "severe_requests")
              .join(hist_avg, ["nta2020", "category"], "left")
              .withColumn("alert", (F.col("requests") >= ALERT_MIN)
                          & (F.col("requests") >= ALERT_FACTOR * F.coalesce("hist_daily_avg", F.lit(0.0))))
              .withColumn("batch_id", F.lit(batch_id)))
        df.write.mode("append").parquet(OUT + "/nta_daily")
        alerts = df.where("alert").orderBy(F.desc("requests"))
        if db is not None:
            rows = df.drop("batch_id").withColumn("day", F.col("day").cast("timestamp")).toPandas()
            upsert(db, "nta_daily_live", rows.astype(object).where(rows.notna(), None).to_dict("records"),
                   ["day", "nta2020", "category"])
        print(f"[nta_daily batch {batch_id}] {df.count():,} windows updated, {alerts.count()} alerts", flush=True)
        alerts.select("day", "nta2020", "category", "requests", F.round("hist_daily_avg", 2).alias("hist_avg")) \
            .show(5, truncate=False)

    # Live polls return every request whose record changed, including updates to requests years old.
    # Count a request in its day only (a) the first time it is seen, within the watermark, and (b) if it
    # arrives within LATE_DAYS of being created; later updates refresh water_requests but not the counts.
    # (updated_at is UTC and created_date NYC wall-clock: a 4-5 h offset, small next to 2 days.)
    daily = (events.where("nta2020 is not null")
             .where(F.col("updated_ts").isNull()
                    | (F.col("created_ts") >= F.col("updated_ts") - F.expr(f"INTERVAL {LATE_DAYS} DAYS")))
             # "timestamp" would mean NTZ here (spark.sql.timestampType), so name LTZ explicitly
             .withColumn("event_ts", F.col("created_ts").cast("timestamp_ltz"))
             .withWatermark("event_ts", f"{LATE_DAYS} days")
             .dropDuplicatesWithinWatermark(["unique_key"])
             .groupBy(F.window("event_ts", "1 day"), "nta2020", "category")
             .agg(F.count("*").alias("requests"), F.sum((F.col("severity") == 3).cast("int")).alias("severe_requests")))

    trigger = {"availableNow": True} if once else {"processingTime": "5 seconds"}
    q1 = (events.writeStream.foreachBatch(write_requests).trigger(**trigger)
          .option("checkpointLocation", CKPT + "/requests").start())
    q2 = (daily.writeStream.outputMode("update").foreachBatch(write_daily).trigger(**trigger)
          .option("checkpointLocation", CKPT + "/nta_daily").start())
    q1.awaitTermination()
    q2.awaitTermination()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--files-per-trigger", type=int, default=1)
    a = ap.parse_args()
    main(a.once, a.files_per_trigger)
