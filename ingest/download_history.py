"""Download the full NYC 311 history from the SODA API in monthly CSV chunks.

Usage: python ingest/download_history.py [dest_dir] [workers]   (defaults: data/raw/311, 6)

One file per month (311_YYYY_MM.csv), written to .part and renamed when complete, so a re-run
resumes where it stopped. A month is only accepted if its row count matches the API's count().
Standard library only. Set SODA_APP_TOKEN to raise the API rate limit.
"""
import concurrent.futures as cf
import gzip
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import date

DEST = sys.argv[1] if len(sys.argv) > 1 else "data/raw/311"
WORKERS = int(sys.argv[2]) if len(sys.argv) > 2 else 6
BASE = "https://data.cityofnewyork.us/resource"
TOKEN = os.environ.get("SODA_APP_TOKEN", "")

# Same 44 columns, same order as spark/common.py COLUMNS_311
COLUMNS = (
    "unique_key,created_date,closed_date,agency,agency_name,complaint_type,descriptor,descriptor_2,"
    "location_type,incident_zip,incident_address,street_name,cross_street_1,cross_street_2,"
    "intersection_street_1,intersection_street_2,address_type,city,landmark,facility_type,status,"
    "due_date,resolution_description,resolution_action_updated_date,community_board,council_district,"
    "police_precinct,bbl,borough,x_coordinate_state_plane,y_coordinate_state_plane,"
    "open_data_channel_type,park_facility_name,park_borough,vehicle_type,taxi_company_borough,"
    "taxi_pick_up_location,bridge_highway_name,bridge_highway_direction,road_ramp,"
    "bridge_highway_segment,latitude,longitude,location"
)


def months():
    today = date.today()
    for y in range(2010, today.year + 1):
        for m in range(1, 13):
            if (y, m) > (today.year, today.month):
                return
            yield y, m


def dataset_for(y: int) -> str:
    return "76ig-c548" if y < 2020 else "erm2-nwe9"


def where(y: int, m: int) -> str:
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return f"created_date >= '{y}-{m:02d}-01T00:00:00' and created_date < '{ny}-{nm:02d}-01T00:00:00'"


def request(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"Accept-Encoding": "gzip"})
    if TOKEN:
        req.add_header("X-App-Token", TOKEN)
    with urllib.request.urlopen(req, timeout=900) as r:
        body = r.read()
        return gzip.decompress(body) if r.headers.get("Content-Encoding") == "gzip" else body


def api_count(y: int, m: int) -> int:
    q = urllib.parse.urlencode({"$select": "count(*) as n", "$where": where(y, m)})
    return int(json.loads(request(f"{BASE}/{dataset_for(y)}.json?{q}"))[0]["n"])


def fetch(y: int, m: int, retries: int = 5) -> str:
    out = os.path.join(DEST, f"311_{y}_{m:02d}.csv")
    if os.path.exists(out):
        return f"{y}-{m:02d} skip"
    q = urllib.parse.urlencode({
        "$select": COLUMNS, "$where": where(y, m), "$order": "unique_key", "$limit": 5_000_000,
    })
    url = f"{BASE}/{dataset_for(y)}.csv?{q}"
    for attempt in range(retries):
        try:
            expected = api_count(y, m)
            body = request(url)
            # Count CSV records, not lines: quoted fields may contain newlines
            got = sum(1 for _ in __import__("csv").reader(body.decode("utf-8").splitlines(True))) - 1
            if got != expected:
                raise ValueError(f"row count {got:,} != API count {expected:,}")
            with open(out + ".part", "wb") as f:
                f.write(body)
            os.replace(out + ".part", out)
            return f"{y}-{m:02d} ok {got:,} rows {len(body) / 1e6:.0f} MB"
        except Exception as e:
            if attempt == retries - 1:
                return f"{y}-{m:02d} FAILED: {e}"
            time.sleep(30 * (attempt + 1))


if __name__ == "__main__":
    os.makedirs(DEST, exist_ok=True)
    t0 = time.time()
    with cf.ThreadPoolExecutor(WORKERS) as pool:
        for msg in pool.map(lambda ym: fetch(*ym), list(months())):
            print(f"[{time.time() - t0:6.0f}s] {msg}", flush=True)
