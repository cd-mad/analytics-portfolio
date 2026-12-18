-- One row per airport code in the flight data, with its BTS name and flight counts.
with sides as (
    select
        origin              as airport
        , origin_airport_id as airport_id
        , origin_city       as city
        , origin_state      as state
        , flight_date
        , 1                 as is_departure
    from {{ ref('stg_bts_ontime') }}

    union all

    select
        dest
        , dest_airport_id
        , dest_city
        , dest_state
        , flight_date
        , 0
    from {{ ref('stg_bts_ontime') }}
)

, airports as (
    select
        airport
        , max_by(airport_id, flight_date)   as airport_id
        , max_by(city, flight_date)         as city
        , max_by(state, flight_date)        as state
        , cast(sum(is_departure) as int)    as departures
        , cast(sum(1 - is_departure) as int) as arrivals
        , min(flight_date)                  as first_flight_date
        , max(flight_date)                  as last_flight_date
    from sides
    group by airport
)

select
    a.airport
    , a.airport_id
    , coalesce(n.airport_name, a.city)      as airport_name
    , a.city
    , a.state
    , a.departures
    , a.arrivals
    , a.first_flight_date
    , a.last_flight_date
from airports as a
left join {{ ref('stg_bts_airports') }} as n
    on a.airport_id = n.airport_id
