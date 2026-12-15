-- Average vehicles per hour of the day at each count location, by city, count
-- year and weekday vs weekend. Holidays, partial days and days with no recorded
-- traffic (counter failures) are left out. The app averages locations to get a
-- street or citywide profile, so every location weighs the same.
with days as (
    select
        'Seattle'                                             as city
        , location_key
        , location_name
        , street_name
        , count_year
        , day_type
        , hour
        , vehicles
        , is_holiday
        , day_total
        , 24                                                  as hours_in_day
    from {{ ref('int_seattle_location_hourly') }}
    union all
    select
        'Philadelphia'                                        as city
        , location_key
        , location_name
        , street_name
        , count_year
        , day_type
        , hour
        , vehicles
        , is_holiday
        , day_total
        , hours_in_day
    from {{ ref('int_philly_location_hourly') }}
)

select
    city
    , street_name
    , location_key
    , location_name
    , count_year
    , day_type
    , hour
    , avg(vehicles)                                           as avg_vehicles
    , count(*)                                                as days
from days
where not is_holiday
    and day_total > 0
    and hours_in_day = 24
    and count_year between 2023 and 2024
group by
    city
    , street_name
    , location_key
    , location_name
    , count_year
    , day_type
    , hour
