-- Each flight with the two rules that decide which delay figures it counts in:
--   departure delay: every flight that wasn't cancelled (diverted flights did depart);
--   arrival delay:   flights that weren't cancelled or diverted (they reached their destination).
-- A flight also needs its delay recorded: 1 of the 20 million flights in 2024-2026 (YX 5859
-- JFK-MVY, 2025-09-06) reached its destination with no arrival time, and is left out of
-- arrival delay rather than counted as on time.
select
    flight_date
    , airline
    , origin
    , dest
    , is_cancelled
    , cancellation_code
    , is_diverted
    , not is_cancelled and dep_delay is not null                        as is_departed
    , not is_cancelled and not is_diverted and arr_delay is not null    as is_arrived
    , dep_delay
    , dep_delay_minutes
    , is_dep_15_late
    , arr_delay
    , arr_delay_minutes
    , is_arr_15_late
    , carrier_delay_minutes
    , weather_delay_minutes
    , nas_delay_minutes
    , security_delay_minutes
    , late_aircraft_delay_minutes
from {{ ref('stg_bts_ontime') }}
