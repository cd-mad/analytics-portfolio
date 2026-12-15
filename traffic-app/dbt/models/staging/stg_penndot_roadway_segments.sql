-- Street names of PennDOT road segments (route + segment number is the key).
select distinct
    st_rt_no                                                 as route_no,
    seg_no                                                   as segment_no,
    {{ clean_street_name(normalize_philly_street('street_name')) }} as street_name
from {{ source('raw', 'penndot_roadway_segments') }}
where street_name is not null
