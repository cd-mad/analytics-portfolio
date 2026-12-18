/*
  One row per day x airport x airline, carrying both sides of the airport:
    dep_*  flights scheduled to leave the airport that day (departure delay belongs to the origin)
    arr_*  flights scheduled to arrive (arrival delay belongs to the destination)
  Sums and counts only, never ratios, so the app can add rows across days, airlines and
  airports and divide at the end. Cancelled flights are counted but left out of delay
  figures; diverted flights are left out of arrival delay.
  Cause minutes come from flights that arrived 15+ minutes late (BTS fills them only then):
  arr_cause_* for late arrivals into the airport, dep_cause_* for flights leaving it that
  arrived late at their destination.
*/
with departures as (
    select
        flight_date
        , origin                                                            as airport
        , airline
        , count(*)                                                          as dep_flights
        , sum(case when is_cancelled then 1 else 0 end)                     as dep_cancelled
        , sum(case when cancellation_code = 'A' then 1 else 0 end)          as dep_cancelled_carrier
        , sum(case when cancellation_code = 'B' then 1 else 0 end)          as dep_cancelled_weather
        , sum(case when cancellation_code = 'C' then 1 else 0 end)          as dep_cancelled_nas
        , sum(case when cancellation_code = 'D' then 1 else 0 end)          as dep_cancelled_security
        , sum(case when is_diverted then 1 else 0 end)                      as dep_diverted
        , sum(case when is_departed then 1 else 0 end)                      as dep_flown
        , coalesce(sum(case when is_departed then dep_delay_minutes end), 0) as dep_delay_minutes
        , sum(case when is_departed and is_dep_15_late then 1 else 0 end)   as dep_late_15
        , sum(case when is_arrived and is_arr_15_late then 1 else 0 end)    as dep_arr_late_15
        , coalesce(sum(carrier_delay_minutes), 0)                           as dep_cause_carrier_minutes
        , coalesce(sum(late_aircraft_delay_minutes), 0)                     as dep_cause_late_aircraft_minutes
        , coalesce(sum(nas_delay_minutes), 0)                               as dep_cause_nas_minutes
        , coalesce(sum(weather_delay_minutes), 0)                           as dep_cause_weather_minutes
        , coalesce(sum(security_delay_minutes), 0)                          as dep_cause_security_minutes
    from {{ ref('int_flights') }}
    group by
        flight_date
        , origin
        , airline
)

, arrivals as (
    select
        flight_date
        , dest                                                              as airport
        , airline
        , count(*)                                                          as arr_flights
        , sum(case when is_cancelled then 1 else 0 end)                     as arr_cancelled
        , sum(case when cancellation_code = 'A' then 1 else 0 end)          as arr_cancelled_carrier
        , sum(case when cancellation_code = 'B' then 1 else 0 end)          as arr_cancelled_weather
        , sum(case when cancellation_code = 'C' then 1 else 0 end)          as arr_cancelled_nas
        , sum(case when cancellation_code = 'D' then 1 else 0 end)          as arr_cancelled_security
        , sum(case when is_diverted then 1 else 0 end)                      as arr_diverted
        , sum(case when is_arrived then 1 else 0 end)                       as arr_completed
        , coalesce(sum(case when is_arrived then arr_delay_minutes end), 0) as arr_delay_minutes
        , sum(case when is_arrived and is_arr_15_late then 1 else 0 end)    as arr_late_15
        , coalesce(sum(carrier_delay_minutes), 0)                           as arr_cause_carrier_minutes
        , coalesce(sum(late_aircraft_delay_minutes), 0)                     as arr_cause_late_aircraft_minutes
        , coalesce(sum(nas_delay_minutes), 0)                               as arr_cause_nas_minutes
        , coalesce(sum(weather_delay_minutes), 0)                           as arr_cause_weather_minutes
        , coalesce(sum(security_delay_minutes), 0)                          as arr_cause_security_minutes
    from {{ ref('int_flights') }}
    group by
        flight_date
        , dest
        , airline
)

select
    coalesce(d.flight_date, a.flight_date)                  as flight_date
    , coalesce(d.airport, a.airport)                        as airport
    , coalesce(d.airline, a.airline)                        as airline
    , cast(coalesce(d.dep_flights, 0) as int)               as dep_flights
    , cast(coalesce(d.dep_cancelled, 0) as int)             as dep_cancelled
    , cast(coalesce(d.dep_cancelled_carrier, 0) as int)     as dep_cancelled_carrier
    , cast(coalesce(d.dep_cancelled_weather, 0) as int)     as dep_cancelled_weather
    , cast(coalesce(d.dep_cancelled_nas, 0) as int)         as dep_cancelled_nas
    , cast(coalesce(d.dep_cancelled_security, 0) as int)    as dep_cancelled_security
    , cast(coalesce(d.dep_diverted, 0) as int)              as dep_diverted
    , cast(coalesce(d.dep_flown, 0) as int)                 as dep_flown
    , cast(coalesce(d.dep_delay_minutes, 0) as int)         as dep_delay_minutes
    , cast(coalesce(d.dep_late_15, 0) as int)               as dep_late_15
    , cast(coalesce(d.dep_arr_late_15, 0) as int)           as dep_arr_late_15
    , cast(coalesce(d.dep_cause_carrier_minutes, 0) as int)       as dep_cause_carrier_minutes
    , cast(coalesce(d.dep_cause_late_aircraft_minutes, 0) as int) as dep_cause_late_aircraft_minutes
    , cast(coalesce(d.dep_cause_nas_minutes, 0) as int)           as dep_cause_nas_minutes
    , cast(coalesce(d.dep_cause_weather_minutes, 0) as int)       as dep_cause_weather_minutes
    , cast(coalesce(d.dep_cause_security_minutes, 0) as int)      as dep_cause_security_minutes
    , cast(coalesce(a.arr_flights, 0) as int)               as arr_flights
    , cast(coalesce(a.arr_cancelled, 0) as int)             as arr_cancelled
    , cast(coalesce(a.arr_cancelled_carrier, 0) as int)     as arr_cancelled_carrier
    , cast(coalesce(a.arr_cancelled_weather, 0) as int)     as arr_cancelled_weather
    , cast(coalesce(a.arr_cancelled_nas, 0) as int)         as arr_cancelled_nas
    , cast(coalesce(a.arr_cancelled_security, 0) as int)    as arr_cancelled_security
    , cast(coalesce(a.arr_diverted, 0) as int)              as arr_diverted
    , cast(coalesce(a.arr_completed, 0) as int)             as arr_completed
    , cast(coalesce(a.arr_delay_minutes, 0) as int)         as arr_delay_minutes
    , cast(coalesce(a.arr_late_15, 0) as int)               as arr_late_15
    , cast(coalesce(a.arr_cause_carrier_minutes, 0) as int)       as arr_cause_carrier_minutes
    , cast(coalesce(a.arr_cause_late_aircraft_minutes, 0) as int) as arr_cause_late_aircraft_minutes
    , cast(coalesce(a.arr_cause_nas_minutes, 0) as int)           as arr_cause_nas_minutes
    , cast(coalesce(a.arr_cause_weather_minutes, 0) as int)       as arr_cause_weather_minutes
    , cast(coalesce(a.arr_cause_security_minutes, 0) as int)      as arr_cause_security_minutes
from departures as d
full outer join arrivals as a
    on d.flight_date = a.flight_date
    and d.airport = a.airport
    and d.airline = a.airline
