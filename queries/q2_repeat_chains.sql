-- Q2. Repeat-complaint detection: chronic locations
-- Question: where does the same problem come back to the same block again and again?
-- Definition (same as spark/gold.py): same category, same 0.001-degree grid cell (~110 m x 85 m),
--           filed within 90 days of the previous one = a repeat. Consecutive repeats form a chain.
-- Technique: LAG over (cell, category) ordered by time, gaps-and-islands with a running SUM to number
--            the chains, then chain length and duration; only chains still active in the last 12 months.
with f as (
    select cell_id, category, nta2020, created_date,
           date_diff('second', lag(created_date) over w, created_date) / 86400.0 as gap_days
    from fact
    where cell_id is not null
    window w as (partition by cell_id, category order by created_date)
), chains as (
    select *, sum(case when gap_days <= 90 then 0 else 1 end)
                  over (partition by cell_id, category order by created_date
                        rows between unbounded preceding and current row) as chain_no
    from f
), c as (
    select cell_id, category, chain_no, any_value(nta2020) as nta2020, count(*) as requests,
           strftime(min(created_date), '%Y-%m-%d') as first_day, strftime(max(created_date), '%Y-%m-%d') as last_day
    from chains group by cell_id, category, chain_no
)
select c.cell_id, c.category, d.ntaname, d.boroname, c.requests, c.first_day, c.last_day,
       date_diff('day', c.first_day::date, c.last_day::date) as days_open
from c left join dim_nta d using (nta2020)
where c.last_day::date > (select max(created_date) from fact) - interval 12 month
order by c.requests desc
limit 15
