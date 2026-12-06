-- Q1. Raw complaint volume vs complaints per 1,000 of ALL 311 requests: who moves?
-- Question: big, busy neighbourhoods file more of every complaint. Which NTAs are water hot spots
--           once you divide by their overall 311 activity, and how far does each one move?
-- Technique: two aggregations over 45.7 M requests joined per NTA, two RANK() windows, rank shift.
with t as (
    select nta2020,
           count(*) as all_311,
           count(*) filter (where is_water) as water
    from req
    where year >= 2020 and nta2020 is not null
    group by nta2020
), ranked as (
    select t.*, round(1000.0 * water / all_311, 1) as water_per_1k_311,
           rank() over (order by water desc) as raw_rank,
           rank() over (order by 1000.0 * water / all_311 desc) as norm_rank
    from t join dim_nta using (nta2020)
    where ntatype = '0'                       -- residential NTAs only
)
select r.nta2020, d.ntaname, d.boroname, water, all_311, water_per_1k_311, raw_rank, norm_rank,
       raw_rank - norm_rank as moved_up
from ranked r join dim_nta d using (nta2020)
order by norm_rank
limit 15
