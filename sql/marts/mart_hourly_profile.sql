-- Per station: traffic by hour of day, weekday vs weekend, on complete days only.
-- Stores sums and counts (not averages) so the app can re-aggregate any set of
-- stations correctly: avg = sum(total_volume) / sum(station_hours).
-- Join to dim_station on (state_cd, station_id) for road type, area and city.
select
    h.year,
    h.state_cd,
    h.station_id,
    h.is_weekend,
    h.hour_of_day,
    sum(h.volume)   as total_volume,
    count(*)        as station_hours
from int_station_hourly h
join int_station_daily d
    on  h.station_id = d.station_id
    and h.state_cd   = d.state_cd
    and h.count_date = d.count_date
where d.is_complete_day
group by all
