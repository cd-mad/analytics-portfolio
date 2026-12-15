-- Hourly vehicle counts: one row per study, day of the week and hour.
-- Source columns hr01_total..hr24_total are hours ending 1..24, so hr01 = 0:00-1:00.
select
    study_id
    , weekday                                                 as day_of_week  -- 1 = Sunday ... 7 = Saturday
    , case when weekday in (1, 7) then 'Weekend' else 'Weekday' end as day_type
    , holiday_yn = 'Y'                                        as is_holiday
    , stack(24,
        0, hr01_total, 1, hr02_total, 2, hr03_total, 3, hr04_total,
        4, hr05_total, 5, hr06_total, 6, hr07_total, 7, hr08_total,
        8, hr09_total, 9, hr10_total, 10, hr11_total, 11, hr12_total,
        12, hr13_total, 13, hr14_total, 14, hr15_total, 15, hr16_total,
        16, hr17_total, 17, hr18_total, 18, hr19_total, 19, hr20_total,
        20, hr21_total, 21, hr22_total, 22, hr23_total, 23, hr24_total
    )                                                         as (hour, vehicles)
from {{ source('raw', 'sdot_study_hourly') }}
