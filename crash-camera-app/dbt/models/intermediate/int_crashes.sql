-- One row per Philadelphia crash with its flags. A crash with no flags row gets false flags.
select
    crashes.crn
    , crashes.crash_year
    , crashes.crash_month
    , crashes.latitude
    , crashes.longitude
    , crashes.latitude is not null
        and crashes.longitude is not null                     as has_coordinates
    , crashes.tcd_type = 2                                    as is_traffic_signal
    , coalesce(flags.is_running_red_light, false)             as is_running_red_light
    , coalesce(flags.is_angle_crash, false)                   as is_angle_crash
    , coalesce(flags.is_signalized_intersection, false)       as is_signalized_intersection
    , coalesce(flags.is_fatal_or_serious_injury, false)       as is_fatal_or_serious_injury
    , coalesce(flags.is_interstate, false)                    as is_interstate
from {{ ref('stg_penndot_crashes') }} as crashes
left join {{ ref('stg_penndot_crash_flags') }} as flags
    on crashes.crn = flags.crn
    and crashes.crash_year = flags.crash_year
