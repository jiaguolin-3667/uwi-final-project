"""Feed new and changed water requests into the streaming landing folder as JSON-lines files.

  live    poll the SODA API for water requests whose :updated_at is newer than the saved watermark
  replay  re-emit historical requests from bronze Parquet, one simulated hour per file, at a set pace

Usage:
  ./run.sh streaming/poller.py live [--every SECONDS]          (one poll if --every is omitted)
  ./run.sh streaming/poller.py replay --start 2023-09-28 --end 2023-10-01 [--pace 2]

Each file is written to a temp name and renamed, so Spark never reads a half-written file.
"""
import argparse
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

DATA = os.environ.get("UWI_DATA", "data")
LANDING = f"{DATA}/landing"
STATE = f"{DATA}/state/poller.json"
API = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"
WATER_TYPES = ["Water System", "Sewer", "Water Conservation", "Water Maintenance",
               "Sewer Maintenance", "Water Quality"]
FIELDS = ["unique_key", "created_date", "closed_date", "agency", "complaint_type", "descriptor", "status",
          "borough", "incident_zip", "latitude", "longitude", "open_data_channel_type",
          "resolution_description", "resolution_action_updated_date"]


def write_batch(records: list, name: str) -> None:
    if not records:
        return
    os.makedirs(LANDING, exist_ok=True)
    tmp = os.path.join(LANDING, f".{name}.tmp")
    with open(tmp, "w") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
    os.replace(tmp, os.path.join(LANDING, f"{name}.json"))


def poll_once() -> int:
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    # First run: start two days back so the latest daily refresh is picked up
    wm = state.get("updated_at") or (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S")
    types = ",".join(f"'{t}'" for t in WATER_TYPES)
    total, offset, newest = 0, 0, wm
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    while True:
        q = urllib.parse.urlencode({
            "$select": ",".join(FIELDS + [":updated_at"]),
            "$where": f"agency='DEP' and complaint_type in ({types}) and :updated_at > '{wm}'",
            "$order": ":updated_at, unique_key", "$limit": 50000, "$offset": offset,
        })
        req = urllib.request.Request(f"{API}?{q}")
        if os.environ.get("SODA_APP_TOKEN"):
            req.add_header("X-App-Token", os.environ["SODA_APP_TOKEN"])
        with urllib.request.urlopen(req, timeout=300) as r:
            rows = json.load(r)
        for row in rows:
            row["updated_at"] = row.pop(":updated_at")
        write_batch(rows, f"live_{stamp}_{offset:07d}")
        total += len(rows)
        if rows:
            newest = max(newest, rows[-1]["updated_at"].rstrip("Z"))
        if len(rows) < 50000:
            break
        offset += 50000
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump({"updated_at": newest}, open(STATE, "w"))
    print(f"live poll: {total:,} new or changed water requests (watermark {wm} -> {newest})", flush=True)
    return total


def replay(start: str, end: str, pace: float) -> None:
    import duckdb  # only needed for replay

    types = ",".join(f"'{t}'" for t in WATER_TYPES)
    sql = f"""
        select {', '.join(FIELDS)}, created_date as updated_at
        from read_parquet('{DATA}/bronze/service_requests/*/*.parquet', hive_partitioning = true)
        where agency = 'DEP' and complaint_type in ({types})
          and created_date >= '{start}' and created_date < '{end}'
        order by created_date"""
    df = duckdb.sql(sql).df()
    for c in ["created_date", "closed_date", "resolution_action_updated_date", "updated_at"]:
        df[c] = df[c].dt.strftime("%Y-%m-%dT%H:%M:%S")
    df["unique_key"] = df["unique_key"].astype(str)
    df = df.astype(object).where(df.notna(), None)
    hours = df["created_date"].str[:13]
    print(f"replay: {len(df):,} requests from {start} to {end}, {hours.nunique()} simulated hours", flush=True)
    for h, part in df.groupby(hours, sort=True):
        write_batch(part.to_dict("records"), f"replay_{h.replace(':', '').replace('-', '')}")
        print(f"  {h}:00  {len(part):4d} requests", flush=True)
        time.sleep(pace)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["live", "replay"])
    ap.add_argument("--every", type=int, help="live: poll repeatedly, every N seconds")
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--pace", type=float, default=2.0, help="replay: seconds between simulated hours")
    a = ap.parse_args()
    if a.mode == "replay":
        replay(a.start, a.end, a.pace)
    elif a.every:
        while True:
            poll_once()
            time.sleep(a.every)
    else:
        poll_once()
