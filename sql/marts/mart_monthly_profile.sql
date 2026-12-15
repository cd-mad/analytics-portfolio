-- Average daily vehicles per count location and calendar month, by city.
-- Seattle has about 20 permanent count locations counted every month, so the app
-- builds a seasonal pattern from them. Philadelphia's DVRPC locations were each
-- counted once, so its rows only show when counts were taken.
-- Holidays and partial or empty days are left out.
with days as (
    select distinct 'Seattle' as city, location_key, location_name, street_name,
        count_day, day_total, is_holiday, 24 as hours_in_day
    from int_seattle_location_hourly
    union all
    select distinct 'Philadelphia' as city, location_key, location_name, street_name,
        count_day, day_total, is_holiday, hours_in_day
    from int_philly_location_hourly
)

select
    city,
    street_name,
    location_key,
    location_name,
    year(count_day)                                           as count_year,
    month(count_day)                                          as month,
    avg(day_total)                                            as avg_daily_vehicles,
    count(*)                                                  as days
from days
where not is_holiday
    and day_total > 0
    and hours_in_day = 24
    and year(count_day) between 2023 and 2024
group by city, street_name, location_key, location_name, year(count_day), month(count_day)
