-- Per station and month, on complete days. Average daily volume for any set of
-- stations = sum(total_volume) / sum(station_days).
-- Join to dim_station on (state_cd, station_id) for road type, area and city.
select
    year,
    state_cd,
    station_id,
    month(count_date)  as month,
    sum(daily_volume)  as total_volume,
    count(*)           as station_days
from int_station_daily
where is_complete_day
group by all
