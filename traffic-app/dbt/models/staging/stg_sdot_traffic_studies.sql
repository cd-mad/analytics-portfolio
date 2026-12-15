-- SDOT traffic count studies: one row per study (a week of counts at one spot,
-- for one flow direction or for both directions combined).
-- The title starts with the location: 'RAINIER AVE S, N/O S ALASKA ST; TOTAL FLOW; ...'
with studies as (
    select
        *,
        trim(split(title, ';')[0])                            as location_title,
        -- 'N/O' (north of) -> 'N OF', cased below
        regexp_replace(trim(split(title, ';')[0]), '/O\\b', ' OF') as location_words
    from {{ source('raw', 'sdot_traffic_studies') }}
)

select
    study_id,
    cast(year as int)                                         as study_year,
    location_title                                            as location_key,
    -- 'RAINIER AVE S, N/O S ALASKA ST' -> 'Rainier Ave S, N of S Alaska St'
    replace({{ clean_street_name('location_words') }}, ' Of ', ' of ') as location_name,
    {{ clean_street_name('o_street') }}                       as street_name,
    upper(study_dirflow)                                      as flow_direction,  -- TOTAL = both directions
    study_type,                                               -- VOLUME COUNT or AGGREGATE (sum of directions)
    to_date(start_date)                                       as study_date,
    year(start_date)                                          as count_year,
    actual_days,
    study_adt
from studies
