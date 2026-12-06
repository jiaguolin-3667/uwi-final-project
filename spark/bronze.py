"""Raw monthly 311 CSV chunks -> bronze Parquet (all 44 columns, typed timestamps, partitioned by year).

Usage: ./run.sh spark/bronze.py [csv_glob]   (default: data/raw/311/*.csv)
Prints row counts per source dataset so they can be checked against the SODA API counts.
"""
import sys

from pyspark.sql import functions as F

from common import BRONZE, RAW, SCHEMA_311, spark_session


def main(src: str) -> None:
    spark = spark_session("uwi-bronze")
    df = (
        # Socrata escapes quotes by doubling them (""); Spark's default escape is backslash, which
        # shifts every later column when a field contains "\" - so set escape to the quote character
        spark.read.csv(src, header=True, schema=SCHEMA_311, mode="PERMISSIVE", escape='"',
                       columnNameOfCorruptRecord="_corrupt_record", enforceSchema=True)
        .withColumn("source_file", F.regexp_extract(F.input_file_name(), r"([^/]+)\.csv$", 1))
    )
    # SODA timestamps are ISO-8601 local time; try_to_timestamp returns NULL instead of failing under ANSI mode
    for c in ["created_date", "closed_date", "due_date", "resolution_action_updated_date"]:
        df = df.withColumn(c, F.try_to_timestamp(F.col(c)))
    df = (
        df.withColumn("unique_key", F.col("unique_key").try_cast("long"))
        .withColumn("latitude", F.col("latitude").try_cast("double"))
        .withColumn("longitude", F.col("longitude").try_cast("double"))
        .withColumn("year", F.year("created_date"))
        .withColumn("source_dataset", F.when(F.col("year") < 2020, "76ig-c548").otherwise("erm2-nwe9"))
        .withColumn("ingested_at", F.current_timestamp())
    )
    df.write.mode("overwrite").partitionBy("year").parquet(BRONZE + "/service_requests")

    out = spark.read.parquet(BRONZE + "/service_requests")
    out.groupBy("source_dataset").agg(
        F.count("*").alias("rows"),
        F.sum(F.col("_corrupt_record").isNotNull().cast("int")).alias("corrupt_rows"),
        F.sum(F.col("created_date").isNull().cast("int")).alias("null_created"),
        F.min("created_date").alias("min_created"),
        F.max("created_date").alias("max_created"),
    ).show(truncate=False)
    spark.stop()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else RAW + "/311/*.csv")
