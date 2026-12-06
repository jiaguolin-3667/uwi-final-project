"""Shared Spark session, paths and the 311 column schema."""
import os

from pyspark.sql import SparkSession
from pyspark.sql.types import StringType, StructField, StructType

DATA = os.environ.get("UWI_DATA", "data")
RAW = f"{DATA}/raw"
BRONZE = f"{DATA}/bronze"
SILVER = f"{DATA}/silver"
GOLD = f"{DATA}/gold"

# SODA API field names, in the order ingest/download_history.py requests them.
COLUMNS_311 = [
    "unique_key", "created_date", "closed_date", "agency", "agency_name",
    "complaint_type", "descriptor", "descriptor_2", "location_type", "incident_zip",
    "incident_address", "street_name", "cross_street_1", "cross_street_2",
    "intersection_street_1", "intersection_street_2", "address_type", "city", "landmark",
    "facility_type", "status", "due_date", "resolution_description",
    "resolution_action_updated_date", "community_board", "council_district",
    "police_precinct", "bbl", "borough", "x_coordinate_state_plane",
    "y_coordinate_state_plane", "open_data_channel_type", "park_facility_name",
    "park_borough", "vehicle_type", "taxi_company_borough", "taxi_pick_up_location",
    "bridge_highway_name", "bridge_highway_direction", "road_ramp",
    "bridge_highway_segment", "latitude", "longitude", "location",
]

# Read everything as strings so a bad value never drops a row; types are applied explicitly.
SCHEMA_311 = StructType(
    [StructField(c, StringType()) for c in COLUMNS_311]
    + [StructField("_corrupt_record", StringType())]
)


def local_file(path: str) -> str:
    """Return a local path for a small driver-side file (reference JSON, rules CSV).

    On Dataproc UWI_DATA is a gs:// URI; Spark reads that directly, but json.load / open need a local
    copy, made once with the gcloud CLI that every Dataproc node has.
    """
    if not path.startswith("gs://"):
        return path
    import subprocess
    import tempfile
    dst = os.path.join(tempfile.gettempdir(), "uwi_" + path.replace("gs://", "").replace("/", "_"))
    if not os.path.exists(dst):
        subprocess.run(["gcloud", "storage", "cp", path, dst], check=True, capture_output=True)
    return dst


def spark_session(app: str) -> SparkSession:
    return (
        SparkSession.builder.appName(app)
        .master(os.environ.get("SPARK_MASTER", "local[*]"))
        .config("spark.driver.memory", os.environ.get("SPARK_DRIVER_MEMORY", "8g"))
        .config("spark.sql.session.timeZone", "America/New_York")
        # SODA timestamps are NYC wall-clock with no offset. Keep them that way (TIMESTAMP_NTZ) so Spark,
        # DuckDB and MongoDB all read the same local time; the default (INT96 UTC instants) made DuckDB
        # show UTC wall-clock, shifting every day boundary by 4-5 hours.
        .config("spark.sql.timestampType", "TIMESTAMP_NTZ")
        .config("spark.sql.parquet.compression.codec", "zstd")
        .config("spark.sql.shuffle.partitions", "64")
        .getOrCreate()
    )
