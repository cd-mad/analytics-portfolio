-- Each camera site's two street names appear in its cameras' site_location text, which
-- says where each camera actually is. Catches a camera-table name pointing at the wrong
-- street (e.g. "59th St @ Walnut St" for a camera at 58th St). For a site named like
-- "City Hall (Broad St @ Penn Sq)" the streets are the ones in parentheses.
with sites as (
    select distinct
        intersection
        , coalesce(nullif(regexp_extract(intersection, '\\((.*)\\)', 1), ''), intersection) as streets
    from {{ ref('camera_intersections') }}
)

, site_streets as (
    select
        intersection
        , upper(split(trim(street), ' ')[0])                  as street_word
    from sites
    lateral view explode(split(streets, ' @ ')) as street
)

, camera_locations as (
    select
        seed.intersection
        , upper(cameras.site_location)                        as site_location
    from {{ ref('stg_red_light_cameras') }} as cameras
    inner join {{ ref('camera_intersections') }} as seed
        on cameras.intersection = seed.camera_intersection
)

select
    site_streets.intersection
    , site_streets.street_word
from site_streets
where not exists (
    select 1
    from camera_locations
    where
        camera_locations.intersection = site_streets.intersection
        and camera_locations.site_location like '%' || site_streets.street_word || '%'
)
