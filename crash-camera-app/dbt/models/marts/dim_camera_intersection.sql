-- One row per camera site, with how many years of crash data come before tickets began.
with site_crashes as (
    select
        intersection
        , count(*)                                            as crashes
    from {{ ref('int_crash_nearest_camera') }}
    group by
        intersection
)

select
    sites.intersection
    , sites.latitude
    , sites.longitude
    , sites.camera_count
    , sites.first_warning_date
    , sites.first_ticket_date
    , sites.ticket_start_year
    , greatest(sites.ticket_start_year - {{ var('first_crash_year') }}, 0) as before_years
    , cast(coalesce(site_crashes.crashes, 0) as int)          as total_crashes
from {{ ref('int_camera_intersections') }} as sites
left join site_crashes
    on sites.intersection = site_crashes.intersection
