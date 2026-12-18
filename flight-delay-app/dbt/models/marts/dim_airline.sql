-- One row per airline in the flight data, with its BTS name and flight count.
with airlines as (
    select
        airline
        , cast(count(*) as int)     as flights
        , min(flight_date)          as first_flight_date
        , max(flight_date)          as last_flight_date
    from {{ ref('stg_bts_ontime') }}
    group by airline
)

select
    a.airline
    , coalesce(n.airline_name, a.airline)   as airline_name
    , a.flights
    , a.first_flight_date
    , a.last_flight_date
from airlines as a
left join {{ ref('stg_bts_airlines') }} as n
    on a.airline = n.airline
