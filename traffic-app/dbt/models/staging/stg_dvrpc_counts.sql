-- DVRPC vehicle counts in Philadelphia: one row per count (usually 1-7 days
-- at one spot, for both directions or one).
select
    recordnum                                                as record_num,
    lower(trim(road)) || '|' || lower(trim(coalesce(fromlmt, ''))) || '|'
        || lower(trim(coalesce(tolmt, '')))                  as location_key,
    -- 'allegheny ave', 'n 34th st', 'n 33rd st' -> 'Allegheny Ave, N 34th St to N 33rd St'
    {{ clean_street_name('road') }}
        || coalesce(', ' || {{ clean_street_name('fromlmt') }}, '')
        || coalesce(' to ' || {{ clean_street_name('tolmt') }}, '')  as location_name,
    {{ clean_street_name(normalize_philly_street('road')) }} as street_name,
    lower(cntdir)                                            as flow_direction,  -- both, north, south, ...
    type                                                     as count_type,
    to_date(setdate)                                         as count_date,
    cast(setyear as int)                                     as count_year,
    volume                                                   as daily_volume,
    lon,
    lat
from {{ source('raw', 'dvrpc_counts') }}
