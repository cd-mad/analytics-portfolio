-- One row per station / direction / lane / date / hour, typed and labeled.
-- Source: raw TMAS hourly volume (all strings), partitioned by year and state_cd.
select
    cast(year as int)                                   as year,
    state_cd,
    station_id,
    -- Join key for station locations, which drop the zero padding ('000385' -> '385')
    coalesce(nullif(regexp_replace(trim(station_id), '^0+', ''), ''), '0') as station_key,
    cast(fsystem_cd as int)                             as fsystem_cd,
    -- HPMS functional system codes
    case fsystem_cd
        when '1' then 'Interstate'
        when '2' then 'Freeway / Expressway'
        when '3' then 'Principal Arterial'
        when '4' then 'Minor Arterial'
        when '5' then 'Major Collector'
        when '6' then 'Minor Collector'
        when '7' then 'Local'
    end                                                 as road_type,
    case rural_urban when 'U' then 'Urban' when 'R' then 'Rural' end as area_type,
    direction,
    cast(lane as int)                                   as lane,  -- 0 = all lanes combined, if reported
    make_date(cast(year as int), cast(month as int), cast(day as int)) as count_date,
    cast(substr(hours, 1, 2) as int)                    as hour_of_day,
    week_day = 'Weekend'                                as is_weekend,
    cast(veh_count as int)                              as veh_count
from tmas_volume
where veh_count is not null
