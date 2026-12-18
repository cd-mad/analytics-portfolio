-- Each airport code maps to one BTS airport ID in the years loaded, so the mart's airport
-- code is a safe key and the name looked up by ID belongs to it.
select
    airport
    , count(distinct airport_id)    as ids
from (
    select origin as airport, origin_airport_id as airport_id from {{ ref('stg_bts_ontime') }}
    union all
    select dest, dest_airport_id from {{ ref('stg_bts_ontime') }}
)
group by airport
having count(distinct airport_id) > 1
