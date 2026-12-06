"""Download the small reference datasets: NTA polygons, DEP hydrants, DEP catch basins, NOAA precipitation.

NOAA: the hourly LCD feed for Central Park stops on 2025-08-25 (check-in finding), so daily rainfall now
comes from GHCN-Daily for three NYC stations (config/rain_stations.csv), 2010 to today. The LCD file is
kept only to cross-check the two sources.

Usage: python ingest/download_reference.py [dest_dir]   (default: data/raw/reference)
Standard library only. Re-running skips files that already exist.
"""
import csv
import io
import json
import os
import sys
import time
import urllib.parse
import urllib.request

DEST = sys.argv[1] if len(sys.argv) > 1 else "data/raw/reference"
SODA = "https://data.cityofnewyork.us/resource"
NOAA = "https://www.ncei.noaa.gov/access/services/data/v1"
NOAA_STATION = "72505394728"  # NY Central Park (LCD); hourly data available 2010 through mid-2025
NOAA_YEARS = range(2010, 2026)


def get(url: str, retries: int = 4) -> bytes:
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=300) as r:
                return r.read()
        except Exception as e:  # network hiccups: back off and retry
            if attempt == retries - 1:
                raise
            print(f"  retry {attempt + 1} after {e}")
            time.sleep(15 * (attempt + 1))


def soda_all(dataset: str, fmt: str = "json", page: int = 50000) -> list:
    rows, offset = [], 0
    while True:
        q = urllib.parse.urlencode({"$limit": page, "$offset": offset, "$order": ":id"})
        batch = json.loads(get(f"{SODA}/{dataset}.{fmt}?{q}"))
        rows += batch
        if len(batch) < page:
            return rows
        offset += page


def save_soda(dataset: str, name: str) -> None:
    path = os.path.join(DEST, f"{name}.json")
    if os.path.exists(path):
        print(f"{name}: exists, skipping")
        return
    rows = soda_all(dataset)
    with open(path, "w") as f:
        json.dump(rows, f)
    print(f"{name}: {len(rows):,} records")


def save_noaa() -> None:
    path = os.path.join(DEST, "noaa_central_park_hourly.csv")
    if os.path.exists(path):
        print("noaa: exists, skipping")
        return
    out_rows, header = [], None
    for y in NOAA_YEARS:
        q = urllib.parse.urlencode({
            "dataset": "local-climatological-data", "stations": NOAA_STATION,
            "startDate": f"{y}-01-01", "endDate": f"{y}-12-31",
            "dataTypes": "HourlyPrecipitation", "format": "csv", "units": "standard",
        })
        reader = csv.reader(io.StringIO(get(f"{NOAA}?{q}").decode()))
        header = next(reader)
        rows = list(reader)
        out_rows += rows
        print(f"  noaa {y}: {len(rows):,} rows")
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(out_rows)
    print(f"noaa: {len(out_rows):,} rows")


def save_ghcnd() -> None:
    """GHCN-Daily PRCP (inches) for every station in config/rain_stations.csv. Always re-downloaded:
    it is small and the last days fill in over time."""
    path = os.path.join(DEST, "noaa_ghcnd_daily.csv")
    stations = [r["station"] for r in csv.DictReader(open("config/rain_stations.csv"))]
    q = urllib.parse.urlencode({
        "dataset": "daily-summaries", "stations": ",".join(stations), "dataTypes": "PRCP",
        "startDate": "2010-01-01", "endDate": time.strftime("%Y-%m-%d"), "format": "csv", "units": "standard",
    })
    body = get(f"{NOAA}?{q}").decode()
    with open(path, "w") as f:
        f.write(body)
    rows = list(csv.DictReader(io.StringIO(body)))
    for s in stations:
        days = [r["DATE"] for r in rows if r["STATION"] == s and r["PRCP"] != ""]
        print(f"  ghcnd {s}: {len(days):,} days, {min(days)} to {max(days)}")


if __name__ == "__main__":
    os.makedirs(DEST, exist_ok=True)
    save_soda("9nt8-h7nd", "nta2020")
    save_soda("5bgh-vtsn", "hydrants")
    save_soda("2w2g-fk3i", "catch_basins")
    save_noaa()
    save_ghcnd()
