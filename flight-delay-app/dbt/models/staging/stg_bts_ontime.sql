-- One row per scheduled flight: text cast to dates, numbers and booleans; blanks become null.
select
    to_date(flightdate)                                     as flight_date
    , cast(year as int)                                     as file_year
    , cast(month as int)                                    as file_month
    , trim(reporting_airline)                               as airline
    , nullif(trim(tail_number), '')                         as tail_number
    , {{ to_number('flight_number_reporting_airline', 'int') }} as flight_number
    , {{ to_number('originairportid', 'int') }}             as origin_airport_id
    , trim(origin)                                          as origin
    , trim(origincityname)                                  as origin_city
    , trim(originstate)                                     as origin_state
    , {{ to_number('destairportid', 'int') }}               as dest_airport_id
    , trim(dest)                                            as dest
    , trim(destcityname)                                    as dest_city
    , trim(deststate)                                       as dest_state
    , {{ hhmm_to_minutes('crsdeptime') }}                   as scheduled_dep_minute
    , {{ hhmm_to_minutes('deptime') }}                      as actual_dep_minute
    , {{ hhmm_to_minutes('crsarrtime') }}                   as scheduled_arr_minute
    , {{ hhmm_to_minutes('arrtime') }}                      as actual_arr_minute
    , {{ to_number('depdelay', 'int') }}                    as dep_delay
    , {{ to_number('depdelayminutes', 'int') }}             as dep_delay_minutes
    , {{ to_flag('depdel15') }}                             as is_dep_15_late
    , {{ to_number('arrdelay', 'int') }}                    as arr_delay
    , {{ to_number('arrdelayminutes', 'int') }}             as arr_delay_minutes
    , {{ to_flag('arrdel15') }}                             as is_arr_15_late
    , {{ to_number('taxiout', 'int') }}                     as taxi_out_minutes
    , {{ to_number('taxiin', 'int') }}                      as taxi_in_minutes
    , coalesce({{ to_flag('cancelled') }}, false)           as is_cancelled
    , nullif(trim(cancellationcode), '')                    as cancellation_code
    , coalesce({{ to_flag('diverted') }}, false)            as is_diverted
    , {{ to_number('airtime', 'int') }}                     as air_time_minutes
    , {{ to_number('distance', 'int') }}                    as distance_miles
    -- Cause minutes: filled only for flights arriving 15+ minutes late, otherwise null (not 0)
    , {{ to_number('carrierdelay', 'int') }}                as carrier_delay_minutes
    , {{ to_number('weatherdelay', 'int') }}                as weather_delay_minutes
    , {{ to_number('nasdelay', 'int') }}                    as nas_delay_minutes
    , {{ to_number('securitydelay', 'int') }}               as security_delay_minutes
    , {{ to_number('lateaircraftdelay', 'int') }}           as late_aircraft_delay_minutes
from {{ source('raw', 'bts_ontime') }}
