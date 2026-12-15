-- SDOT arterial traffic volumes: one row per line piece per yearly layer.
-- A yearly layer holds the latest available count for each flow segment, so
-- `count_date` can be older than `layer_year`.
select
    cast(year as int)                                       as layer_year,
    flowsegid                                               as segment_id,
    fid                                                     as piece_id,
    -- 'NE 45TH ST' -> 'NE 45th St': title case, but compass directions and
    -- travel-direction suffixes stay upper case (NE, NW, SE, SW, EB, WB, NB, SB)
    regexp_replace(regexp_replace(regexp_replace(regexp_replace(
    regexp_replace(regexp_replace(regexp_replace(regexp_replace(
        initcap(regexp_replace(trim(stname_ord), ',\\s*', ', ')),  -- 'A ST,B AVE' -> 'A St, B Ave'
        '\\bNe\\b', 'NE'), '\\bNw\\b', 'NW'), '\\bSe\\b', 'SE'), '\\bSw\\b', 'SW'),
        '\\bEb\\b', 'EB'), '\\bWb\\b', 'WB'), '\\bNb\\b', 'NB'), '\\bSb\\b', 'SB')
                                                            as street_name,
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
from sdot_arterial_volumes
