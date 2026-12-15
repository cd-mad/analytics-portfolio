-- SDOT arterial traffic volumes: one row per line piece per yearly layer.
-- A yearly layer holds the latest available count for each flow segment, so
-- `count_date` can be older than `layer_year`.
select
    cast(year as int)                                       as layer_year,
    flowsegid                                               as segment_id,
    fid                                                     as piece_id,
    {{ clean_street_name('stname_ord') }}                   as street_name,
    to_date(start_date)                                     as count_date,
    year(start_date)                                        as count_year,
    nullif(adt, 0)                                          as adt,    -- average daily traffic
    nullif(awdt, 0)                                         as awdt,   -- average weekday daily traffic
    nullif(ampk, 0)                                         as am_peak_volume,  -- vehicles in the AM peak hour
    nullif(pmpk, 0)                                         as pm_peak_volume,  -- vehicles in the PM peak hour
    -- 'Study', 'Study(Normalized24)', 'Study - 13-15' = counted; 'Estimate' (and the 'Esimate' typo)
    case when lower(dataqualit) like 'es%' then 'Estimate' else 'Count' end as volume_source,
    dataqualit                                              as data_quality_raw,
    length_ft,
    paths_json
from {{ source('raw', 'sdot_arterial_volumes') }}
