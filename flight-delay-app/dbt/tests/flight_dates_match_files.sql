-- Every flight's date falls in the month of the file it came from.
select
    flight_date
    , file_year
    , file_month
from {{ ref('stg_bts_ontime') }}
where
    year(flight_date) != file_year
    or month(flight_date) != file_month
