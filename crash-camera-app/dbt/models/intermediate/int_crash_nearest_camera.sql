-- Crashes within camera_radius_m of a camera site, each at its nearest site. Interstate
-- crashes are left out: an expressway can pass under a site (I-676 at Broad & Vine).
-- A box of +-0.002 degrees (~220 m north-south, ~170 m east-west) skips far pairs first.
with candidates as (
    select
        crashes.crn
        , crashes.crash_year
        , sites.intersection
        , {{ distance_m('crashes.latitude', 'crashes.longitude', 'sites.latitude', 'sites.longitude') }} as distance_m
    from {{ ref('int_crashes') }} as crashes
    cross join {{ ref('int_camera_intersections') }} as sites
    where
        crashes.has_coordinates
        and not crashes.is_interstate
        and abs(crashes.latitude - sites.latitude) < 0.002
        and abs(crashes.longitude - sites.longitude) < 0.002
)

, ranked as (
    select
        crn
        , crash_year
        , intersection
        , distance_m
        , row_number() over (partition by crn order by distance_m, intersection) as nearness_rank
    from candidates
    where distance_m <= {{ var('camera_radius_m') }}
)

select
    crn
    , crash_year
    , intersection
    , round(distance_m, 2)                                    as distance_m
from ranked
where nearness_rank = 1
