-- Per-station data quality and volume: how many days each counter reported
-- in full, and its typical daily traffic. Coverage is measured against the
-- days present in the loaded data (any station), so it stays meaningful
-- when only part of a year has been downloaded.
-- Join to dim_station on (state_cd, station_id) for road type, area, city, location.
with period as (
    select year, state_cd, count(distinct count_date) as days_in_period
    from int_station_daily
    group by all
)

select
    d.year,
    d.state_cd,
    d.station_id,
    count(*)                                              as days_reported,
    sum(case when d.is_complete_day then 1 else 0 end)    as complete_days,
    p.days_in_period,
    round(sum(case when d.is_complete_day then 1 else 0 end) / p.days_in_period, 3)
                                                          as pct_complete,
    round(avg(case when d.is_complete_day then d.daily_volume end), 0)
                                                          as avg_daily_volume
from int_station_daily d
join period p on d.year = p.year and d.state_cd = p.state_cd
group by all
