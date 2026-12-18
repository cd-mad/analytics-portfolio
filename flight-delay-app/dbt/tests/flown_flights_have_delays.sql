-- Flights that departed have a departure delay, flights that reached their destination an
-- arrival delay, and late arrivals their cause minutes (on-time ones none). BTS breaks this for
-- a handful of flights (4 of 20 million in 2024-2026: one arrival with no arrival time, three
-- late Frontier arrivals with no causes), so it warns on any and fails only past 100.
-- int_flights leaves flights without a delay out of the delay figures.
{{ config(severity='error', warn_if='>0', error_if='>100') }}
select
    flight_date
    , airline
    , flight_number
    , origin
    , dest
from {{ ref('stg_bts_ontime') }}
where
    (not is_cancelled and (dep_delay is null or dep_delay_minutes is null or is_dep_15_late is null))
    or (not is_cancelled and not is_diverted and (arr_delay is null or arr_delay_minutes is null or is_arr_15_late is null))
    or (is_arr_15_late and carrier_delay_minutes is null)
    or (not is_arr_15_late and carrier_delay_minutes is not null)
