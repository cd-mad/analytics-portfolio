/*
  How many flights left (or arrived) how many minutes early or late, per month x airport x
  airline x direction, one bin per whole minute. Medians can't be rebuilt from daily
  medians, but they can from these counts: the app adds bins across the months, airlines
  and airports picked and walks to the middle flight.
  Signed delay (negative = early). Flights earlier or later than the vars
  histogram_min_minutes / histogram_max_minutes are counted in the edge bins.
  Same rules as the daily mart: departures exclude cancelled flights; arrivals exclude
  cancelled and diverted flights.
*/
with delays as (
    select
        trunc(flight_date, 'MM')    as month_start
        , origin                    as airport
        , airline
        , 'departure'               as direction
        , dep_delay                 as delay
    from {{ ref('int_flights') }}
    where is_departed

    union all

    select
        trunc(flight_date, 'MM')    as month_start
        , dest                      as airport
        , airline
        , 'arrival'                 as direction
        , arr_delay                 as delay
    from {{ ref('int_flights') }}
    where is_arrived
)

select
    month_start
    , airport
    , airline
    , direction
    , cast(least(greatest(delay, {{ var('histogram_min_minutes') }}), {{ var('histogram_max_minutes') }}) as int) as delay_minutes
    , cast(count(*) as int)         as flights
from delays
where delay is not null
group by
    month_start
    , airport
    , airline
    , direction
    , cast(least(greatest(delay, {{ var('histogram_min_minutes') }}), {{ var('histogram_max_minutes') }}) as int)
