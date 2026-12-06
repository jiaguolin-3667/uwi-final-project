"""EDA over the bronze / silver / gold Parquet with DuckDB. Writes figures to eda/figures and numbers to eda/eda_results.md.

Usage: ./run.sh eda/eda.py
"""
import os

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

DATA = os.environ.get("UWI_DATA", "data")
FIG = "eda/figures"
os.makedirs(FIG, exist_ok=True)
con = duckdb.connect()
con.sql(f"""
    create view bronze  as select * from read_parquet('{DATA}/bronze/service_requests/*/*.parquet', hive_partitioning=true);
    create view req     as select * from read_parquet('{DATA}/silver/request_nta/*/*.parquet', hive_partitioning=true);
    create view fact    as select * from read_parquet('{DATA}/silver/fact_water_request/*/*.parquet', hive_partitioning=true);
    create view dim_nta as select * from read_parquet('{DATA}/silver/dim_nta/*.parquet');
    create view weather as select * from read_parquet('{DATA}/gold/weather_daily/*.parquet');
    create view base    as select * from read_parquet('{DATA}/gold/baseline_nta_month/*.parquet');
    create view rain    as select * from read_parquet('{DATA}/gold/rain_response_nta/*.parquet');
""")
out = []


def section(title, sql):
    df = con.sql(sql).df()
    out.append(f"## {title}\n\n```sql\n{sql.strip()}\n```\n\n{df.to_markdown(index=False)}\n")
    print(f"\n== {title}\n{df.to_string(index=False)}")
    return df


def save(name):
    plt.tight_layout()
    plt.savefig(f"{FIG}/{name}.png", dpi=160)
    plt.close()


# 1. Shape
section("Shape: all 311 vs water requests per year", """
    select year, count(*) as all_requests, sum(is_water::int) as water_requests,
           round(100.0 * sum(is_water::int) / count(*), 2) as water_pct
    from req group by year order by year""")
section("Duplicate unique_key in bronze", """
    select count(*) as rows, count(distinct unique_key) as distinct_keys, count(*) - count(distinct unique_key) as duplicates
    from bronze""")

# 2. Missing values in the fields the analysis depends on
section("Missing values in the water fact table (%)", """
    select count(*) as rows,
           round(100.0 * count_if(latitude is null) / count(*), 2)        as no_coords_pct,
           round(100.0 * count_if(not geo_valid) / count(*), 2)           as outside_nyc_or_missing_pct,
           round(100.0 * count_if(nta2020 is null) / count(*), 2)         as no_nta_pct,
           round(100.0 * count_if(closed_date is null) / count(*), 2)     as not_closed_pct,
           round(100.0 * count_if(incident_zip is null) / count(*), 2)    as no_zip_pct,
           round(100.0 * count_if(descriptor is null) / count(*), 2)      as no_descriptor_pct
    from fact""")

# 3. Outliers in time to close
section("Time-to-close quality flags", """
    select close_flag, count(*) as requests, round(100.0 * count(*) / sum(count(*)) over (), 2) as pct
    from fact group by close_flag order by requests desc""")
section("Extreme closed_date values", """
    select min(closed_date) as earliest_closed, max(closed_date) as latest_closed,
           count_if(closed_date > now()) as closed_in_future
    from fact""")
ttc = section("Hours to close by category (valid closures only)", """
    select category, count(*) as n,
           round(quantile_cont(hours_to_close, 0.5), 1) as p50_h,
           round(quantile_cont(hours_to_close, 0.9), 1) as p90_h,
           round(quantile_cont(hours_to_close, 0.99), 1) as p99_h
    from fact where close_flag = 'ok' group by category order by n desc""")

# 4. Distributions over time
mix = con.sql("""
    select year, category, count(*) as n from fact group by all order by year""").df()
pivot = mix.pivot(index="year", columns="category", values="n").fillna(0)
pivot = pivot[pivot.sum().sort_values(ascending=False).index]
pivot.plot(kind="bar", stacked=True, figsize=(10, 5), colormap="tab20", width=0.85)
plt.title("Water-related 311 requests per year, by category")
plt.ylabel("requests")
plt.legend(bbox_to_anchor=(1.01, 1), loc="upper left", fontsize=8)
save("01_requests_by_year_category")

season = con.sql("""
    select month(created_date) as m, category, count(*) / count(distinct year) as per_year
    from fact where category in ('flooding','sewer_backup','hydrant','supply_failure','water_quality')
    group by all order by m""").df()
for c, g in season.groupby("category"):
    plt.plot(g["m"], g["per_year"], marker="o", label=c)
plt.xticks(range(1, 13))
plt.title("Seasonality: average requests per calendar month")
plt.xlabel("month")
plt.legend(fontsize=8)
save("02_seasonality")

# 5. First result: normalising by 311 usage changes the ranking
top = section("Top NTAs: raw water count vs water per 1,000 311 requests (2020 onward)", """
    with t as (
      select b.nta2020, any_value(d.ntaname) as ntaname, any_value(d.boroname) as borough,
             sum(water_requests) as water, sum(all_requests) as all_311
      from base b join dim_nta d using (nta2020)
      where year(month) >= 2020 group by b.nta2020)
    select ntaname, borough, water, all_311, round(1000.0 * water / all_311, 1) as water_per_1k,
           rank() over (order by water desc) as rank_raw,
           rank() over (order by 1000.0 * water / all_311 desc) as rank_normalised
    from t where all_311 >= 5000 order by water_per_1k desc limit 15""")
plt.figure(figsize=(9, 6))
plt.barh(top["ntaname"].str[:38][::-1], top["water_per_1k"][::-1], color="#1f5f8b")
plt.title("Water requests per 1,000 311 requests (2020 onward, top 15 NTAs)")
plt.xlabel("water requests per 1,000 311 requests")
save("03_top_ntas_normalised")

# 6. Second result: heavy rain and storm-related requests, citywide, by lag
lag = section("Storm-related requests (flooding, sewer backup, drainage) by days after rain", """
    with daily as (
      select created_date::date as day, count(*) as storm_requests
      from fact where category in ('flooding','sewer_backup','drainage_asset') group by 1),
    w as (select day, precip_in, heavy_rain, dry from weather)
    select case when w.dry then 'dry day' when w.heavy_rain then 'heavy-rain day (>= 1 in)' else 'other rain' end as day_type,
           count(*) as days,
           round(avg(coalesce(d0.storm_requests, 0)), 1) as same_day,
           round(avg(coalesce(d1.storm_requests, 0)), 1) as next_day,
           round(avg(coalesce(d2.storm_requests, 0)), 1) as two_days_later
    from w
    left join daily d0 on d0.day = w.day
    left join daily d1 on d1.day = w.day + 1
    left join daily d2 on d2.day = w.day + 2
    where w.day >= '2010-01-01' group by 1 order by same_day""")
lag.set_index("day_type")[["same_day", "next_day", "two_days_later"]].plot(kind="bar", figsize=(8, 4.5))
plt.title("Citywide storm-related requests per day, by day type (Central Park rain)")
plt.ylabel("requests per day")
plt.xticks(rotation=0)
save("04_rain_lag")

section("NTAs most sensitive to heavy rain (min. 1 storm request per heavy-rain day)", """
    select d.ntaname, d.boroname, round(per_heavy_day, 2) as per_heavy_day, round(per_dry_day, 3) as per_dry_day, rain_ratio
    from rain r join dim_nta d using (nta2020)
    where per_heavy_day >= 1 order by rain_ratio desc limit 10""")

with open("eda/eda_results.md", "w") as f:
    f.write("# EDA results\n\nGenerated by `eda/eda.py` from the Parquet layers.\n\n" + "\n".join(out))
print("\nwrote eda/eda_results.md and", len(os.listdir(FIG)), "figures")
