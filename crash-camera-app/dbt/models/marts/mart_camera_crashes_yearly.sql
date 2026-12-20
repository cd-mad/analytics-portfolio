-- Crashes within the camera radius of each site, every year (0 when none), labeled by
-- whether the year is before, the year of, or after the year tickets began.
with site_crashes as (
    select
        nearest.intersection
        , nearest.crash_year
        , count(*)                                            as crashes
        , count_if(crashes.is_running_red_light)              as red_light_running_crashes
        , count_if(crashes.is_angle_crash)                    as angle_crashes
        , count_if(crashes.is_fatal_or_serious_injury)        as serious_or_fatal_crashes
    from {{ ref('int_crash_nearest_camera') }} as nearest
    inner join {{ ref('int_crashes') }} as crashes
        on nearest.crn = crashes.crn
    group by
        nearest.intersection
        , nearest.crash_year
)

select
    sites.intersection
    , years.crash_year
    , case
        when years.crash_year < sites.ticket_start_year then 'before'
        when years.crash_year = sites.ticket_start_year then 'start year'
        else 'after'
      end                                                     as period
    , cast(coalesce(site_crashes.crashes, 0) as int)          as crashes
    , cast(coalesce(site_crashes.red_light_running_crashes, 0) as int) as red_light_running_crashes
    , cast(coalesce(site_crashes.angle_crashes, 0) as int)    as angle_crashes
    , cast(coalesce(site_crashes.serious_or_fatal_crashes, 0) as int) as serious_or_fatal_crashes
from {{ ref('int_camera_intersections') }} as sites
cross join {{ crash_years() }} as years
left join site_crashes
    on sites.intersection = site_crashes.intersection
    and years.crash_year = site_crashes.crash_year
