-- Hourly vehicles per count location and count day, both directions combined,
-- with each vehicle counted once.
-- A two-way location is usually studied per direction AND as a TOTAL study
-- (AGGREGATE of the directions, or a both-direction counter). Use the TOTAL
-- study where a location has one; one-way streets only have directional studies,
-- which are summed per location and start date.
with flagged as (
    select
        *
        , max(case when flow_direction = 'TOTAL' then 1 else 0 end)
            over (partition by location_key)                  as location_has_total
    from {{ ref('stg_sdot_traffic_studies') }}
),

selected as (
    select *
    from flagged
    where flow_direction <> 'TOTAL' and location_has_total = 0
    union all
    -- at most one TOTAL study per location and start date; prefer a direct count
    select * except (rn)
    from (
        select
            *
            , row_number() over (
                partition by location_key, study_date
                order by case when study_type = 'VOLUME COUNT' then 0 else 1 end, study_id
            )                                                 as rn
        from flagged
        where flow_direction = 'TOTAL'
    )
    where rn = 1
),

combined as (
    select
        s.location_key
        , max(s.location_name)                                as location_name
        , max(s.street_name)                                  as street_name
        , s.study_date
        , s.count_year
        , h.day_of_week
        , h.day_type
        , bool_or(h.is_holiday)                               as is_holiday
        , h.hour
        , sum(h.vehicles)                                     as vehicles
    from selected as s
    inner join {{ ref('stg_sdot_study_hourly') }} as h
        on s.study_id = h.study_id
    group by
        s.location_key
        , s.study_date
        , s.count_year
        , h.day_of_week
        , h.day_type
        , h.hour
)

select
    *
    -- the calendar date of this day of the study week (rows carry only the day of week)
    , date_add(study_date, cast(pmod(day_of_week - dayofweek(study_date), 7) as int)) as count_day
    , sum(vehicles) over (partition by location_key, study_date, day_of_week) as day_total
from combined
