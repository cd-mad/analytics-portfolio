-- Station total volume per hour (all directions and lanes).
-- Some states report lane 0 (all lanes combined) instead of, or as well as, individual
-- lanes. Use lane 0 when present so lanes aren't double-counted.
with by_direction as (
    select
        year, state_cd, station_id, fsystem_cd, road_type, area_type,
        direction, count_date, hour_of_day, is_weekend,
        coalesce(
            sum(case when lane = 0 then veh_count end),
            sum(case when lane <> 0 then veh_count end)
        ) as volume
    from stg_tmas_volume
    group by all
)

select
    year, state_cd, station_id, fsystem_cd, road_type, area_type,
    count_date, hour_of_day, is_weekend,
    sum(volume) as volume
from by_direction
group by all
