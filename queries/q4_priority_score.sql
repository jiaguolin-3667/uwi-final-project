-- Q4. Priority score, recomputed in SQL from the monthly gold tables (Spark computed it in gold.py)
-- Question: which residential NTAs should DEP inspect first over the last 12 months?
-- Technique: 12-month window on monthly aggregates, five PERCENT_RANK() windows, weighted sum.
--            The result is compared with Spark's gold.priority_v0 in the last column (ask it twice).
with lm as (select max(month) as m from fact),
w12 as (  -- quantile_disc: like Spark's percentile_approx it returns an actual value
    select nta2020, sum(requests) as water_12m, sum(repeat_requests) as repeat_12m,
           sum(severe_requests) as severe_12m, quantile_disc(median_hours_to_close, 0.5) as median_close_h
    from water_month, lm where month > m - interval 12 month group by nta2020
), b12 as (
    select nta2020, sum(all_requests) as all_12m
    from baseline, lm where month > m - interval 12 month group by nta2020
), x as (
    select w12.*, all_12m, r.rain_ratio,
           -- ranked on the same rounded values gold.py stores (rounding creates ties, which changes ranks)
           round(1000.0 * water_12m / all_12m, 1) as rate, round(repeat_12m / water_12m, 3) as repeat_share,
           round(severe_12m / water_12m, 3) as severe_share
    from w12 join b12 using (nta2020) join dim_nta d using (nta2020)
    left join rain r using (nta2020)
    where d.ntatype = '0'
), s as (
    select *, round(100 * (
        0.35 * percent_rank() over (order by rate asc nulls first) +
        0.25 * percent_rank() over (order by repeat_share asc nulls first) +
        0.20 * percent_rank() over (order by severe_share asc nulls first) +
        0.10 * percent_rank() over (order by median_close_h asc nulls first) +
        0.10 * percent_rank() over (order by rain_ratio asc nulls first)), 1) as score_sql
    from x
)
select row_number() over (order by score_sql desc) as rank, s.nta2020, d.ntaname, d.boroname,
       s.water_12m, round(s.rate, 1) as water_per_1k_311, round(s.repeat_share, 3) as repeat_share,
       s.rain_ratio, s.score_sql, p.priority_score as score_spark
from s join dim_nta d using (nta2020) join priority p using (nta2020)
order by score_sql desc
limit 10
