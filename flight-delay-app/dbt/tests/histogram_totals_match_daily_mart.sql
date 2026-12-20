-- The delay histogram holds exactly the flights the daily mart counts in its delay figures:
-- per month, airport, airline and side, its bins add up to dep_flown / arr_completed.
with histogram as (
    select
        month_start
        , airport
        , airline
        , direction
        , sum(flights)          as flights
    from {{ ref('mart_monthly_delay_histogram') }}
    group by
        month_start
        , airport
        , airline
        , direction
)

, daily as (
    select
        trunc(flight_date, 'MM')    as month_start
        , airport
        , airline
        , 'departure'               as direction
        , sum(dep_flown)            as flights
    from {{ ref('mart_daily_airport_airline_delay') }}
    group by
        trunc(flight_date, 'MM')
        , airport
        , airline

    union all

    select
        trunc(flight_date, 'MM')
        , airport
        , airline
        , 'arrival'
        , sum(arr_completed)
    from {{ ref('mart_daily_airport_airline_delay') }}
    group by
        trunc(flight_date, 'MM')
        , airport
        , airline
)

select
    coalesce(d.month_start, h.month_start)  as month_start
    , coalesce(d.airport, h.airport)        as airport
    , coalesce(d.airline, h.airline)        as airline
    , coalesce(d.direction, h.direction)    as direction
    , d.flights                             as daily_flights
    , h.flights                             as histogram_flights
from daily as d
full outer join histogram as h
    on d.month_start = h.month_start
    and d.airport = h.airport
    and d.airline = h.airline
    and d.direction = h.direction
where coalesce(d.flights, 0) != coalesce(h.flights, 0)
