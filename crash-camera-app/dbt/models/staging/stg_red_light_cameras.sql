-- Red light cameras: one row per camera approach, with the dates warnings and tickets began.
select
    site_id
    , trim(intersection)                                      as intersection
    , site_location
    , to_date(warnings, 'MM/dd/yyyy hh:mm:ss a')              as warning_start_date
    , to_date(citations, 'MM/dd/yyyy hh:mm:ss a')             as ticket_start_date
    , cast(number_of_approaches as int)                       as number_of_approaches
    , sensor_type
from {{ source('raw', 'red_light_cameras') }}
