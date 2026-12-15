-- Hourly vehicles per DVRPC count. Partial days were dropped at download.
select
    recordnum                                                as record_num,
    to_date(hour_start)                                      as count_day,
    dayofweek(hour_start)                                    as day_of_week,  -- 1 = Sunday ... 7 = Saturday
    case when dayofweek(hour_start) in (1, 7) then 'Weekend' else 'Weekday' end as day_type,
    hour(hour_start)                                         as hour,
    vehicles
from {{ source('raw', 'dvrpc_count_hourly') }}
