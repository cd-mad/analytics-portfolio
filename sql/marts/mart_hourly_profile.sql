-- Average vehicles per hour of the day at each count location, by count year
-- and weekday vs weekend. Holidays and days with no recorded traffic (counter
-- failures) are left out. The app averages locations to get a street or
-- citywide profile, so every location weighs the same.
select
    street_name,
    location_key,
    location_name,
    count_year,
    day_type,
    hour,
    avg(vehicles)                                             as avg_vehicles,
    count(*)                                                  as days
from int_location_hourly
where not is_holiday
    and day_total > 0
    and count_year between 2023 and 2024
group by street_name, location_key, location_name, count_year, day_type, hour
