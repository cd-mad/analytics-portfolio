-- One row per counting station seen in the volume data, with its location
-- (when the NTAD stations table has it) and the nearest city whose radius
-- it falls within (seeds/cities.csv).
with volume_stations as (
    select
        state_cd,
        station_id,
        station_key,
        -- a station's classification can be revised mid-year; keep the most common
        mode(fsystem_cd)  as fsystem_cd,
        mode(road_type)   as road_type,
        mode(area_type)   as area_type
    from stg_tmas_volume
    group by state_cd, station_id, station_key
),

located as (
    select
        v.*,
        l.latitude,
        l.longitude,
        l.latitude is not null                                   as has_location,
        -- data-quality check: do both sources agree on the road classification?
        l.fsystem_cd = v.fsystem_cd and l.area_type = v.area_type as location_class_matches
    from volume_stations v
    left join stg_tmas_stations l
        on v.state_cd = l.state_cd
       and v.station_key = l.station_key
),

city_distances as (
    select
        s.state_cd,
        s.station_id,
        c.city,
        -- haversine distance in km
        2 * 6371 * asin(sqrt(
            pow(sin(radians(cast(c.latitude as double) - s.latitude) / 2), 2)
            + cos(radians(s.latitude)) * cos(radians(cast(c.latitude as double)))
            * pow(sin(radians(cast(c.longitude as double) - s.longitude) / 2), 2)
        )) as distance_km,
        cast(c.radius_km as double) as radius_km
    from located s
    join cities c on s.state_cd = c.state_cd
    where s.has_location
),

nearest_city as (
    select state_cd, station_id, city, distance_km
    from (
        select *, row_number() over (partition by state_cd, station_id order by distance_km) as rn
        from city_distances
        where distance_km <= radius_km
    )
    where rn = 1
)

select
    l.state_cd,
    l.station_id,
    l.fsystem_cd,
    l.road_type,
    l.area_type,
    l.has_location,
    l.location_class_matches,
    l.latitude,
    l.longitude,
    n.city,
    round(n.distance_km, 1) as city_distance_km
from located l
left join nearest_city n
    on l.state_cd = n.state_cd
   and l.station_id = n.station_id
