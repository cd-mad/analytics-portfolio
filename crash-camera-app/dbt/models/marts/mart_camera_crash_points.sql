-- Each crash matched to a camera site, with its point and period, for the map.
select
    nearest.crn
    , nearest.intersection
    , nearest.crash_year
    , case
        when nearest.crash_year < sites.ticket_start_year then 'before'
        when nearest.crash_year = sites.ticket_start_year then 'start year'
        else 'after'
      end                                                     as period
    , crashes.latitude
    , crashes.longitude
    , crashes.is_running_red_light
    , crashes.is_fatal_or_serious_injury
from {{ ref('int_crash_nearest_camera') }} as nearest
inner join {{ ref('int_crashes') }} as crashes
    on nearest.crn = crashes.crn
inner join {{ ref('int_camera_intersections') }} as sites
    on nearest.intersection = sites.intersection
