-- Q5. Streaming vs batch: does Structured Streaming count the 29 Sep 2023 storm the same as batch?
-- The stream (streaming/stream_job.py) wrote 1-day windows in update mode, so a window can appear in
-- several micro-batches; the final value is the row from the latest batch.
-- Technique: ROW_NUMBER to pick each window's final micro-batch, FULL OUTER JOIN against the batch
--            fact table per day and category, difference column.
with s as (
    select day, category, requests, alert,
           row_number() over (partition by day, nta2020, category order by batch_id desc) as rn
    from stream_daily
), stream as (
    select day, category, sum(requests) as stream_requests, sum(alert::int) as alerts
    from s where rn = 1 group by all
), batch as (
    select created_date::date as day, category, count(*) as batch_requests
    from fact
    where nta2020 is not null and created_date >= '2023-09-27' and created_date < '2023-10-02'
    group by all
)
select strftime(coalesce(b.day, s.day), '%Y-%m-%d') as day, coalesce(b.category, s.category) as category,
       batch_requests, stream_requests, coalesce(stream_requests, 0) - coalesce(batch_requests, 0) as diff,
       alerts
from batch b full join (select * from stream where day between '2023-09-27' and '2023-10-01') s
     on b.day = s.day and b.category = s.category
where coalesce(b.category, s.category) in ('flooding', 'sewer_backup', 'drainage_asset')
order by day, category
