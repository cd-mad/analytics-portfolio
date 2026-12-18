-- PennDOT crash flags (FLAGS table) as booleans, one row per crash.
select
    crn
    , cast(year as int)                                       as crash_year
    , running_red_lt = 1                                      as is_running_red_light
    , signalized_int = 1                                      as is_signalized_intersection
    , angle_crash = 1                                         as is_angle_crash
    , intersection = 1                                        as is_intersection
    , fatal_or_susp_serious_inj = 1                           as is_fatal_or_serious_injury
    , interstate = 1                                          as is_interstate
from {{ source('raw', 'penndot_crash_flags') }}
