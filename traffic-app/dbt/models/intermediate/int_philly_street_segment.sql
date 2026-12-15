-- Philadelphia state-road segments with street names, in the same shape as
-- int_seattle_street_segment. A divided road's directional segments get a
-- direction suffix ('Roosevelt Blvd NB'), since each carries one direction's volume.
select
    t.segment_id,
    concat(
        coalesce(n.street_name, 'SR ' || t.route_no),
        case t.direction when 'N' then ' NB' when 'S' then ' SB' when 'E' then ' EB' when 'W' then ' WB' else '' end
    )                                                        as street_name,
    t.count_date,
    t.count_year,
    t.adt,
    cast(null as bigint)                                     as awdt,
    cast(null as bigint)                                     as am_peak_volume,
    cast(null as bigint)                                     as pm_peak_volume,
    'Count'                                                  as volume_source,
    t.count_type_code                                        as data_quality_raw,
    round(t.length_ft / 5280, 3)                             as length_mi,
    coalesce(t.count_year between 2023 and 2024 and t.adt is not null, false) as is_recent_count,
    array(t.paths_json)                                      as paths
from {{ ref('stg_penndot_roadway_traffic') }} as t
left join {{ ref('stg_penndot_roadway_segments') }} as n
    on t.route_no = n.route_no
    and t.segment_no = n.segment_no
where t.paths_json is not null
