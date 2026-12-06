"""Bronze -> silver: water-request fact table, descriptor and NTA dimensions, NTA lookup for every request.

Usage: ./run.sh spark/silver.py
Outputs (Parquet under data/silver):
  dim_nta             one row per 2020 NTA (key nta2020), with DEP hydrant and catch-basin counts
  dim_descriptor      one row per (complaint_type, descriptor) in scope (key: both), category + severity
  request_nta         one row per 311 request of any type (key unique_key): month, agency, type, nta2020
  fact_water_request  one row per water-related DEP request (key unique_key), cleaned and enriched
"""
import csv
import json
import os

import pandas as pd
import shapely
from pyspark.sql import Window
from pyspark.sql import functions as F

from common import BRONZE, RAW, SILVER, local_file, spark_session

REF = RAW + "/reference"
RULES = os.environ.get("UWI_RULES", "config/descriptor_rules.csv")
WATER_TYPES = ["Water System", "Sewer", "Water Conservation", "Water Maintenance",
               "Sewer Maintenance", "Water Quality"]
# Generous NYC bounding box; points outside are treated as missing coordinates
LAT_MIN, LAT_MAX, LON_MIN, LON_MAX = 40.47, 40.93, -74.27, -73.68
CELL_DEG = 0.001  # ~110 m x 85 m grid cell used to detect repeat complaints at one location


def load_ntas():
    rows = json.load(open(local_file(f"{REF}/nta2020.json")))
    codes = [r["nta2020"] for r in rows]
    geoms = [shapely.geometry.shape(r["the_geom"]) for r in rows]
    meta = pd.DataFrame({
        "nta2020": codes,
        "ntaname": [r["ntaname"] for r in rows],
        "boroname": [r["boroname"] for r in rows],
        "ntatype": [r["ntatype"] for r in rows],
        "area_sqkm": [float(r["shape_area"]) * 0.0929 / 1e6 for r in rows],  # shape_area is in sq ft
    })
    return codes, [shapely.to_wkb(g) for g in geoms], meta


def nta_lookup(codes, wkbs):
    """mapInPandas function: (unique_key, latitude, longitude) -> (unique_key, nta2020)."""
    def fn(batches):
        tree = shapely.STRtree(shapely.from_wkb(wkbs))
        for b in batches:
            ok = b["latitude"].between(LAT_MIN, LAT_MAX) & b["longitude"].between(LON_MIN, LON_MAX)
            out = pd.Series([None] * len(b), index=b.index, dtype=object)
            if ok.any():
                sub = b[ok]
                pts = shapely.points(sub["longitude"].to_numpy(), sub["latitude"].to_numpy())
                pi, ti = tree.query(pts, predicate="within")
                out.loc[sub.index[pi]] = [codes[i] for i in ti]
            yield pd.DataFrame({"unique_key": b["unique_key"], "nta2020": out})
    return fn


def count_points_per_nta(path, codes, wkbs):
    rows = json.load(open(local_file(path)))
    lat = pd.to_numeric(pd.Series([r.get("latitude") for r in rows]), errors="coerce")
    lon = pd.to_numeric(pd.Series([r.get("longitude") for r in rows]), errors="coerce")
    ok = lat.notna() & lon.notna()
    tree = shapely.STRtree(shapely.from_wkb(wkbs))
    _, ti = tree.query(shapely.points(lon[ok].to_numpy(), lat[ok].to_numpy()), predicate="within")
    return pd.Series([codes[i] for i in ti]).value_counts()


def load_rules():
    with open(local_file(RULES)) as f:
        return sorted(csv.DictReader(f), key=lambda r: int(r["order"]))


def categorize(rules):
    """First matching rule wins (case-insensitive regex on the descriptor)."""
    cat = sev = None
    for r in reversed(rules):
        hit = F.lower(F.coalesce(F.col("descriptor"), F.lit(""))).rlike(r["pattern"])
        cat = F.when(hit, r["category"]) if cat is None else F.when(hit, r["category"]).otherwise(cat)
        sev = F.when(hit, int(r["severity"])) if sev is None else F.when(hit, int(r["severity"])).otherwise(sev)
    return cat, sev


def main():
    spark = spark_session("uwi-silver")
    bronze = spark.read.parquet(BRONZE + "/service_requests")
    codes, wkbs, nta_meta = load_ntas()

    # dim_nta with asset counts
    nta_meta["hydrant_count"] = nta_meta["nta2020"].map(
        count_points_per_nta(f"{REF}/hydrants.json", codes, wkbs)).fillna(0).astype(int)
    nta_meta["catch_basin_count"] = nta_meta["nta2020"].map(
        count_points_per_nta(f"{REF}/catch_basins.json", codes, wkbs)).fillna(0).astype(int)
    spark.createDataFrame(nta_meta).write.mode("overwrite").parquet(SILVER + "/dim_nta")

    # NTA for every request (needed for the all-311 normalisation baseline)
    lookup = bronze.select("unique_key", "latitude", "longitude").mapInPandas(
        nta_lookup(codes, wkbs), schema="unique_key long, nta2020 string")
    request_nta = (
        bronze.select("unique_key", "created_date", "year", "agency", "complaint_type")
        .join(lookup, "unique_key", "left")
        .withColumn("month", F.trunc(F.to_date("created_date"), "month"))
        .withColumn("is_water", (F.col("agency") == "DEP") & F.col("complaint_type").isin(WATER_TYPES))
        .dropDuplicates(["unique_key"])
    )
    request_nta.write.mode("overwrite").partitionBy("year").parquet(SILVER + "/request_nta")
    request_nta = spark.read.parquet(SILVER + "/request_nta")

    # Water fact table
    cat, sev = categorize(load_rules())
    latest = Window.partitionBy("unique_key").orderBy(F.col("resolution_action_updated_date").desc_nulls_last())
    # Wall-clock difference: can be off by one hour across a DST change, negligible at this grain
    hours = F.timestamp_diff("SECOND", F.col("created_date"), F.col("closed_date")) / 3600.0
    fact = (
        bronze.where((F.col("agency") == "DEP") & F.col("complaint_type").isin(WATER_TYPES))
        .withColumn("_rn", F.row_number().over(latest)).where("_rn = 1").drop("_rn")
        .join(request_nta.select("unique_key", "nta2020", "month"), "unique_key", "left")
        .withColumn("category", cat).withColumn("severity", sev)
        .withColumn("geo_valid", F.col("latitude").between(LAT_MIN, LAT_MAX)
                    & F.col("longitude").between(LON_MIN, LON_MAX))
        .withColumn("cell_id", F.when(F.col("geo_valid"), F.concat_ws(
            "_", F.floor(F.col("latitude") / CELL_DEG), F.floor(F.col("longitude") / CELL_DEG))))
        .withColumn("hours_to_close", F.when(F.col("closed_date").isNotNull(), F.round(hours, 2)))
        .withColumn("close_flag",
                    F.when(F.col("closed_date").isNull(), "open")
                    .when(F.col("closed_date") > F.localtimestamp(), "future_date")
                    .when(hours < 0, "negative")
                    .when(hours > 24 * 365, "over_1y")
                    .otherwise("ok"))
        .select("unique_key", "created_date", "closed_date", "hours_to_close", "close_flag", "year", "month",
                "complaint_type", "descriptor", "category", "severity", "status", "borough", "incident_zip",
                "latitude", "longitude", "geo_valid", "cell_id", "nta2020", "open_data_channel_type",
                "resolution_description", "resolution_action_updated_date")
    )
    fact.write.mode("overwrite").partitionBy("year").parquet(SILVER + "/fact_water_request")
    fact = spark.read.parquet(SILVER + "/fact_water_request")

    (fact.groupBy("complaint_type", "descriptor", "category", "severity").count()
     .write.mode("overwrite").parquet(SILVER + "/dim_descriptor"))

    print("request_nta rows:", request_nta.count(),
          "| with nta:", request_nta.where("nta2020 is not null").count())
    print("fact_water_request rows:", fact.count())
    fact.groupBy("category").count().orderBy(F.desc("count")).show()
    fact.groupBy("close_flag").count().show()
    spark.stop()


if __name__ == "__main__":
    main()
