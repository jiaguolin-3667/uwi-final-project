-- Q3. Rain response by neighbourhood, judged by each NTA's nearest rain gauge
-- Question: which neighbourhoods flood or back up when it pours, relative to their own dry-day level?
-- Technique: nearest-station lookup (gold.nta_rain_station), a dense NTA x day grid for that station's
--            heavy-rain (>= 1 in) and dry days with zero-filled counts (LEFT JOIN), conditional averages.
with storm as (
    select nta2020, created_date::date as day, count(*) as n
    from fact
    where category in ('flooding', 'sewer_backup', 'drainage_asset') and nta2020 is not null
    group by all
), grid as (
    select s.nta2020, s.station, w.day, w.heavy_rain, coalesce(st.n, 0) as n
    from nta_station s
    join station_weather w on w.station = s.station and (w.heavy_rain or w.dry)
    left join storm st on st.nta2020 = s.nta2020 and st.day = w.day
), per_nta as (
    select nta2020, any_value(station) as station,
           avg(n) filter (where heavy_rain) as per_heavy_day,
           avg(n) filter (where not heavy_rain) as per_dry_day,
           count(*) filter (where heavy_rain) as heavy_days
    from grid group by nta2020
)
select p.nta2020, d.ntaname, d.boroname, s.name as gauge, heavy_days,
       round(per_heavy_day, 2) as per_heavy_day, round(per_dry_day, 3) as per_dry_day,
       round(per_heavy_day / nullif(per_dry_day, 0), 2) as rain_ratio
from per_nta p join dim_nta d using (nta2020) join stations s on s.station = p.station
where per_heavy_day >= 1 and d.ntatype = '0'
order by rain_ratio desc
limit 12
