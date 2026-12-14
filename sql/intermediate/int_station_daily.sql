-- Station total volume per day, with how many of the 24 hours were reported.
-- Only complete days (24 hours) are used for averages downstream, so a counter
-- that dropped out for part of a day doesn't pull averages down.
select
    year, state_cd, station_id, fsystem_cd, road_type, area_type,
    count_date, is_weekend,
    sum(volume)                  as daily_volume,
    count(distinct hour_of_day)  as hours_reported,
    count(distinct hour_of_day) = 24 as is_complete_day
from int_station_hourly
group by all
