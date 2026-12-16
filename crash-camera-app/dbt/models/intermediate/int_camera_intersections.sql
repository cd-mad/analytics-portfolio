-- One row per camera site. The seed maps each camera-table name to its site (some names
-- are wrong) and gives the site's point; a site's dates are its earliest camera's.
select
    sites.intersection
    , first(sites.latitude)                                   as latitude
    , first(sites.longitude)                                  as longitude
    , cast(count(*) as int)                                   as camera_count
    , min(cameras.warning_start_date)                         as first_warning_date
    , min(cameras.ticket_start_date)                          as first_ticket_date
    , year(min(cameras.ticket_start_date))                    as ticket_start_year
from {{ ref('stg_red_light_cameras') }} as cameras
inner join {{ ref('camera_intersections') }} as sites
    on cameras.intersection = sites.camera_intersection
group by
    sites.intersection
