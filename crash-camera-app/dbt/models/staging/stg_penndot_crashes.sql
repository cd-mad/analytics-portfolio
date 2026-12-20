-- Philadelphia crashes (PennDOT CRASH table), one row per crash. A coordinate of 0 means
-- the crash wasn't located, like a missing one.
select
    crn
    , cast(crash_year as int)                                 as crash_year
    , cast(crash_month as int)                                as crash_month
    , nullif(dec_latitude, 0)                                 as latitude
    , nullif(dec_longitude, 0)                                as longitude
    , cast(tcd_type as int)                                   as tcd_type  -- traffic control; 2 = traffic signal
    , cast(intersect_type as int)                             as intersect_type
    , cast(collision_type as int)                             as collision_type
    , cast(fatal_count as int)                                as fatal_count
    , cast(injury_count as int)                               as injury_count
    , cast(max_severity_level as int)                         as max_severity_level
from {{ source('raw', 'penndot_crashes') }}
