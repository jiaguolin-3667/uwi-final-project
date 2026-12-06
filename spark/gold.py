"""Silver -> gold aggregates.

Usage: ./run.sh spark/gold.py
Outputs (Parquet under data/gold):
  baseline_nta_month   (nta2020, month)            all 311 requests vs water requests: the normalisation base
  water_nta_month      (nta2020, month, category)  volume, repeats, severe count, median hours to close
  weather_station_daily (station, day)              GHCN-Daily rainfall, 3 NYC stations, heavy-rain flag
  weather_daily        (day)                        Central Park rainfall + how many stations had heavy rain
  nta_rain_station     (nta2020)                    nearest rain station to the NTA centroid
  rain_response_nta    (nta2020)                    storm-related requests on heavy-rain vs dry days at
                                                    the NTA's own station
  priority_v0          (nta2020)                    first, rule-based priority score over the last 12 months
"""
import csv
import math
import os

import shapely
from pyspark.sql import Window
from pyspark.sql import functions as F

import silver
from common import GOLD, RAW, SILVER, local_file, spark_session

STATIONS = os.environ.get("UWI_STATIONS", "config/rain_stations.csv")
CITY_STATION = "USW00094728"  # Central Park

REPEAT_DAYS = 90          # same category, same ~100 m cell, within 90 days = repeat complaint
HEAVY_RAIN_IN = 1.0       # daily total (inches) that marks a heavy-rain day
STORM_CATEGORIES = ["flooding", "sewer_backup", "drainage_asset"]

# Priority v0 weights: documented and meant to be tuned in the dashboard later
WEIGHTS = {"rate_pct": 0.35, "repeat_pct": 0.25, "severe_pct": 0.2, "slow_pct": 0.1, "rain_pct": 0.1}


def main():
    spark = spark_session("uwi-gold")
    req = spark.read.parquet(SILVER + "/request_nta")
    fact = spark.read.parquet(SILVER + "/fact_water_request")

    baseline = (req.where("nta2020 is not null").groupBy("nta2020", "month")
                .agg(F.count("*").alias("all_requests"), F.sum(F.col("is_water").cast("int")).alias("water_requests")))
    baseline.write.mode("overwrite").parquet(GOLD + "/baseline_nta_month")

    by_cell = Window.partitionBy("cell_id", "category").orderBy("created_date")
    gap_days = F.timestamp_diff("SECOND", F.lag("created_date").over(by_cell), F.col("created_date")) / 86400
    fact = fact.withColumn("is_repeat", F.col("cell_id").isNotNull() & (gap_days <= REPEAT_DAYS))
    water = (fact.where("nta2020 is not null").groupBy("nta2020", "month", "category")
             .agg(F.count("*").alias("requests"),
                  F.sum(F.col("is_repeat").cast("int")).alias("repeat_requests"),
                  F.sum((F.col("severity") == 3).cast("int")).alias("severe_requests"),
                  F.percentile_approx(F.when(F.col("close_flag") == "ok", F.col("hours_to_close")), 0.5)
                  .alias("median_hours_to_close")))
    water.write.mode("overwrite").parquet(GOLD + "/water_nta_month")

    # NOAA GHCN-Daily rainfall for three stations (Central Park, JFK, LaGuardia), 2010 to today.
    # (The hourly LCD feed used at the check-in stops on 2025-08-25; see eda for the cross-check.)
    ghcnd = spark.read.csv(RAW + "/reference/noaa_ghcnd_daily.csv", header=True)
    station_daily = (ghcnd.select(F.col("STATION").alias("station"), F.to_date("DATE").alias("day"),
                                  F.col("PRCP").try_cast("double").alias("precip_in"))
                     .where("precip_in is not null")
                     .withColumn("heavy_rain", F.col("precip_in") >= HEAVY_RAIN_IN)
                     .withColumn("dry", F.col("precip_in") == 0))
    station_daily.write.mode("overwrite").parquet(GOLD + "/weather_station_daily")
    station_daily = spark.read.parquet(GOLD + "/weather_station_daily")

    # weather_daily keeps its check-in meaning (one row per day, Central Park) plus how many stations
    # saw heavy rain that day
    weather = (station_daily.groupBy("day")
               .agg(F.max(F.when(F.col("station") == CITY_STATION, F.col("precip_in"))).alias("precip_in"),
                    F.round(F.avg("precip_in"), 2).alias("mean_station_precip_in"),
                    F.sum(F.col("heavy_rain").cast("int")).alias("stations_heavy"))
               .where("precip_in is not null")
               .withColumn("heavy_rain", F.col("precip_in") >= HEAVY_RAIN_IN)
               .withColumn("dry", F.col("precip_in") == 0))
    weather.write.mode("overwrite").parquet(GOLD + "/weather_daily")

    # Each NTA uses the rain gauge nearest to its centroid
    stations = list(csv.DictReader(open(local_file(STATIONS))))
    codes, wkbs, _ = silver.load_ntas()
    cents = shapely.centroid(shapely.from_wkb(wkbs))
    rows = []
    for code, c in zip(codes, cents):
        # equirectangular distance, fine at city scale
        d = [(math.hypot((c.x - float(s["longitude"])) * 84.3, (c.y - float(s["latitude"])) * 111.0), s["station"])
             for s in stations]
        km, st = min(d)
        rows.append((code, st, round(km, 2)))
    nta_station = spark.createDataFrame(rows, "nta2020 string, station string, station_km double")
    nta_station.write.mode("overwrite").parquet(GOLD + "/nta_rain_station")

    # Storm-related requests per NTA per day, on days its station reports heavy rain or none (zero-filled)
    days = station_daily.where("heavy_rain or dry").select("station", "day", "heavy_rain")
    ntas = fact.where("nta2020 is not null").select("nta2020").distinct().join(nta_station, "nta2020")
    storm = (fact.where(F.col("category").isin(STORM_CATEGORIES) & F.col("nta2020").isNotNull())
             .groupBy("nta2020", F.to_date("created_date").alias("day")).count())
    grid = ntas.join(days, "station").join(storm, ["nta2020", "day"], "left").fillna(0, ["count"])
    rain = (grid.groupBy("nta2020")
            .agg(F.avg(F.when(F.col("heavy_rain"), F.col("count"))).alias("per_heavy_day"),
                 F.avg(F.when(~F.col("heavy_rain"), F.col("count"))).alias("per_dry_day"))
            .withColumn("rain_ratio", F.round(F.col("per_heavy_day") / F.nullif(F.col("per_dry_day"), F.lit(0)), 2)))
    rain.write.mode("overwrite").parquet(GOLD + "/rain_response_nta")
    rain = spark.read.parquet(GOLD + "/rain_response_nta")

    # Priority v0: last 12 full months of data
    last_month = fact.agg(F.max("month")).first()[0]
    recent = lambda df: df.where(F.col("month") > F.add_months(F.lit(last_month), -12))
    w12 = (recent(spark.read.parquet(GOLD + "/water_nta_month")).groupBy("nta2020")
           .agg(F.sum("requests").alias("water_12m"), F.sum("repeat_requests").alias("repeat_12m"),
                F.sum("severe_requests").alias("severe_12m"),
                F.percentile_approx("median_hours_to_close", 0.5).alias("median_close_h")))
    b12 = recent(spark.read.parquet(GOLD + "/baseline_nta_month")).groupBy("nta2020").agg(
        F.sum("all_requests").alias("all_12m"))
    pct = lambda c: F.percent_rank().over(Window.orderBy(F.col(c).asc_nulls_first()))
    # Rank residential NTAs only (ntatype 0): parks, cemeteries, airports and rail yards have so few
    # requests that their ratios are noise (EDA: 3-25 requests a year put them in the top 10)
    residential = spark.read.parquet(SILVER + "/dim_nta").where("ntatype = '0'").select("nta2020")
    score = (w12.join(b12, "nta2020").join(residential, "nta2020")
             .join(rain.select("nta2020", "rain_ratio"), "nta2020", "left")
             .withColumn("water_per_1k_311", F.round(1000 * F.col("water_12m") / F.col("all_12m"), 1))
             .withColumn("repeat_share", F.round(F.col("repeat_12m") / F.col("water_12m"), 3))
             .withColumn("severe_share", F.round(F.col("severe_12m") / F.col("water_12m"), 3))
             .withColumn("rate_pct", pct("water_per_1k_311")).withColumn("repeat_pct", pct("repeat_share"))
             .withColumn("severe_pct", pct("severe_share")).withColumn("slow_pct", pct("median_close_h"))
             .withColumn("rain_pct", pct("rain_ratio"))
             .withColumn("priority_score", F.round(
                 100 * sum(F.coalesce(F.col(c), F.lit(0.0)) * w for c, w in WEIGHTS.items()), 1))
             .join(spark.read.parquet(SILVER + "/dim_nta").select("nta2020", "ntaname", "boroname"), "nta2020"))
    score.write.mode("overwrite").parquet(GOLD + "/priority_v0")

    print("last month in data:", last_month)
    spark.read.parquet(GOLD + "/priority_v0").orderBy(F.desc("priority_score")).select(
        "nta2020", "ntaname", "boroname", "water_12m", "water_per_1k_311", "repeat_share",
        "rain_ratio", "priority_score").show(10, truncate=40)
    spark.stop()


if __name__ == "__main__":
    main()
