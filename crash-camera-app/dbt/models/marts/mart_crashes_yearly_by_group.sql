-- Crashes at traffic signals per year: at camera sites (within the camera radius) and at
-- all other signals. Both groups count only crashes PennDOT coded at a traffic signal, so
-- mid-block crashes near a camera don't inflate the camera group. Crashes without
-- coordinates can't be placed, and interstate crashes are left out, as for the sites.
with signal_crashes as (
    select
        crashes.crash_year
        , case
            when nearest.crn is not null then 'camera intersections'
            else 'other signalized intersections'
          end                                                 as site_group
        , crashes.is_running_red_light
    from {{ ref('int_crashes') }} as crashes
    left join {{ ref('int_crash_nearest_camera') }} as nearest
        on crashes.crn = nearest.crn
    where
        crashes.is_traffic_signal
        and crashes.has_coordinates
        and not crashes.is_interstate
)

, groups as (
    select
        explode(array('camera intersections', 'other signalized intersections')) as site_group
)

, yearly as (
    select
        groups.site_group
        , years.crash_year
        , cast(count(signal_crashes.site_group) as int)       as crashes
        , cast(count_if(signal_crashes.is_running_red_light) as int) as red_light_running_crashes
    from groups
    cross join {{ crash_years() }} as years
    left join signal_crashes
        on groups.site_group = signal_crashes.site_group
        and years.crash_year = signal_crashes.crash_year
    group by
        groups.site_group
        , years.crash_year
)

select
    crash_year
    , site_group
    , crashes
    , red_light_running_crashes
    -- 100 = the group's yearly average; null when the group has no crashes at all
    , round(100 * crashes / nullif(avg(crashes) over (partition by site_group), 0), 2) as crashes_index
from yearly
