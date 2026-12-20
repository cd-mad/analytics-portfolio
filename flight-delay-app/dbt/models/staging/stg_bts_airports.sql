-- BTS airport IDs with names: "Pittsburgh, PA: Pittsburgh International" -> city and airport name.
select
    cast(code as int)                                               as airport_id
    , trim(description)                                             as description
    , trim(regexp_extract(description, '^([^:]*):', 1))             as city_state
    , coalesce(
        nullif(trim(regexp_extract(description, '^[^:]*:(.*)$', 1)), '')
        , trim(description)
    )                                                               as airport_name
from {{ source('raw', 'bts_airports') }}
