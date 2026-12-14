-- TMAS station locations (BTS NTAD), one row per state + station.
-- Source uses state abbreviations and unpadded station IDs; normalize both
-- so they join to the volume data on (state_cd, station_key).
select
    f.state_cd,
    s.station_id                                        as station_id_source,
    coalesce(nullif(regexp_replace(trim(s.station_id), '^0+', ''), ''), '0') as station_key,
    -- functional_class combines road type and area, e.g. '3R' = principal arterial, rural
    cast(substr(s.functional_class, 1, 1) as int)       as fsystem_cd,
    case substr(s.functional_class, 2, 1) when 'U' then 'Urban' when 'R' then 'Rural' end as area_type,
    cast(s.latitude as double)                          as latitude,
    cast(s.longitude as double)                         as longitude
from tmas_stations s
join state_fips f
    on s.state = f.state_abbr
where s.latitude is not null
  and s.longitude is not null
