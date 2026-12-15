-- Hourly vehicles per DVRPC count location and count day, both directions
-- combined, in the same shape as int_seattle_location_hourly. Where a
-- location has a both-direction count for a start date it is used;
-- otherwise the directional counts of that date are summed.
with flagged as (
    select
        *
        , max(case when flow_direction = 'both' then 1 else 0 end)
            over (partition by location_key, count_date)     as has_both
    from {{ ref('stg_dvrpc_counts') }}
),

selected as (
    select * except (has_both)
    from flagged
    where flow_direction <> 'both' and has_both = 0
    union all
    select * except (has_both, rn)
    from (
        select
            *
            , row_number() over (partition by location_key, count_date order by record_num) as rn
        from flagged
        where flow_direction = 'both'
    )
    where rn = 1
),

combined as (
    select
        c.location_key
        , max(c.location_name)                               as location_name
        , max(c.street_name)                                 as street_name
        , c.count_date                                       as study_date
        , c.count_year
        , h.count_day
        , h.day_of_week
        , h.day_type
        , h.hour
        , sum(h.vehicles)                                    as vehicles
    from selected as c
    inner join {{ ref('stg_dvrpc_count_hourly') }} as h
        on c.record_num = h.record_num
    group by
        c.location_key
        , c.count_date
        , c.count_year
        , h.count_day
        , h.day_of_week
        , h.day_type
        , h.hour
)

select
    c.location_key
    , c.location_name
    , c.street_name
    , c.study_date
    , c.count_year
    , c.count_day
    , c.day_of_week
    , c.day_type
    , hol.holiday_date is not null                           as is_holiday
    , c.hour
    , c.vehicles
    , sum(c.vehicles) over (partition by c.location_key, c.study_date, c.count_day) as day_total
    , count(*) over (partition by c.location_key, c.study_date, c.count_day)        as hours_in_day
from combined as c
left join {{ ref('us_federal_holidays') }} as hol
    on c.count_day = to_date(hol.holiday_date)
