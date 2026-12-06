"""Load the serving collections into MongoDB Atlas from the silver / gold Parquet.

Usage: ./run.sh mongo/load.py [--since 2020-01-01] [--nta-only]
  --nta-only  refresh only the nta collection (after a gold rerun); water_requests is kept as is, since
              the live stream keeps it current

  water_requests  one document per water request since --since (_id = unique_key), GeoJSON point,
                  2dsphere + (nta2020, created) + (category, created) indexes. The free M0 tier holds
                  512 MB, so documents are slim and the full history stays in Parquet.
  nta             one document per NTA (_id = nta2020) with asset counts and the priority v0 components
"""
import argparse

import duckdb
import pandas as pd
from pymongo import ASCENDING, GEOSPHERE, InsertOne

from common import get_db

DATA = "data"
BATCH = 5000


def clean(v):
    # pd.isna covers None, NaN and NaT (open requests have no closed date)
    if v is None or (not isinstance(v, (list, dict)) and pd.isna(v)):
        return None
    if hasattr(v, "to_pydatetime"):
        return v.to_pydatetime()
    return v


def main(since: str, nta_only: bool = False):
    db = get_db()
    con = duckdb.connect()
    if not nta_only:
        load_requests(db, con, since)
    load_nta(db, con)
    stats = db.command("dbstats")
    print(f"database size: data {stats['dataSize'] / 1e6:.1f} MB, storage {stats['storageSize'] / 1e6:.1f} MB, "
          f"indexes {stats['indexSize'] / 1e6:.1f} MB (free tier limit 512 MB)")


def load_requests(db, con, since):
    df = con.sql(f"""
        select unique_key, created_date, closed_date, hours_to_close, close_flag, category, severity,
               complaint_type, descriptor, status, borough, incident_zip, nta2020, latitude, longitude
        from read_parquet('{DATA}/silver/fact_water_request/*/*.parquet', hive_partitioning = true)
        where created_date >= '{since}'""").df()
    print(f"water_requests: {len(df):,} documents since {since}")

    coll = db.water_requests
    coll.drop()
    ops = []
    for r in df.itertuples(index=False):
        # clean() every field: missing strings arrive from pandas as float NaN, which MongoDB would store
        # as a value (found by mongo/ask_twice.py: NaN nta2020 slipped past {$ne: null})
        doc = {"_id": int(r.unique_key), "created": clean(r.created_date), "closed": clean(r.closed_date),
               "hours_to_close": clean(r.hours_to_close), "close_flag": clean(r.close_flag),
               "category": clean(r.category), "severity": int(r.severity),
               "complaint_type": clean(r.complaint_type), "descriptor": clean(r.descriptor),
               "status": clean(r.status), "borough": clean(r.borough), "zip": clean(r.incident_zip),
               "nta2020": clean(r.nta2020)}
        if clean(r.latitude) is not None and clean(r.longitude) is not None:
            doc["location"] = {"type": "Point", "coordinates": [float(r.longitude), float(r.latitude)]}
        ops.append(InsertOne({k: v for k, v in doc.items() if v is not None}))
        if len(ops) == BATCH:
            coll.bulk_write(ops, ordered=False)
            ops = []
    if ops:
        coll.bulk_write(ops, ordered=False)
    coll.create_index([("location", GEOSPHERE)])
    coll.create_index([("nta2020", ASCENDING), ("created", ASCENDING)])
    coll.create_index([("category", ASCENDING), ("created", ASCENDING)])


def load_nta(db, con):
    nta = con.sql(f"""
        select d.*, p.* exclude (nta2020, ntaname, boroname)
        from read_parquet('{DATA}/silver/dim_nta/*.parquet') d
        left join read_parquet('{DATA}/gold/priority_v0/*.parquet') p using (nta2020)""").df()
    db.nta.drop()
    db.nta.insert_many([{"_id": r["nta2020"], **{k: clean(v) for k, v in r.items() if k != "nta2020"}}
                        for r in nta.to_dict("records")])
    print(f"nta: {len(nta)} documents")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2020-01-01")
    ap.add_argument("--nta-only", action="store_true")
    a = ap.parse_args()
    main(a.since, a.nta_only)
