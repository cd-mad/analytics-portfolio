-- Every staging flight is counted once on each side of the daily mart: as a departure at its
-- origin and as an arrival at its destination. Cancellations, flights in the delay figures and
-- their delay minutes add up to the flight-level counts too. Returns a row only when
-- something doesn't match.
with staged as (
    select count(*) as staged_flights
    from {{ ref('stg_bts_ontime') }}
)

, flights as (
    select
        count(*)                                                    as flights
        , sum(case when is_cancelled then 1 else 0 end)             as cancelled
        , sum(case when is_departed then 1 else 0 end)              as departed
        , sum(case when is_arrived then 1 else 0 end)               as arrived
        , sum(case when is_departed then dep_delay_minutes end)     as dep_delay_minutes
        , sum(case when is_arrived then arr_delay_minutes end)      as arr_delay_minutes
    from {{ ref('int_flights') }}
)

, mart as (
    select
        sum(dep_flights)        as dep_flights
        , sum(arr_flights)      as arr_flights
        , sum(dep_cancelled)    as dep_cancelled
        , sum(arr_cancelled)    as arr_cancelled
        , sum(dep_flown)        as dep_flown
        , sum(arr_completed)    as arr_completed
        , sum(cast(dep_delay_minutes as bigint)) as dep_delay_minutes
        , sum(cast(arr_delay_minutes as bigint)) as arr_delay_minutes
    from {{ ref('mart_daily_airport_airline_delay') }}
)

select
    s.*
    , f.*
    , m.*
from staged as s
cross join flights as f
cross join mart as m
where
    m.dep_flights != s.staged_flights
    or m.dep_flights != f.flights
    or m.arr_flights != f.flights
    or m.dep_cancelled != f.cancelled
    or m.arr_cancelled != f.cancelled
    or m.dep_flown != f.departed
    or m.arr_completed != f.arrived
    or m.dep_delay_minutes != f.dep_delay_minutes
    or m.arr_delay_minutes != f.arr_delay_minutes
