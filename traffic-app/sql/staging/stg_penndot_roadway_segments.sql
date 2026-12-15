-- Street names of PennDOT road segments (route + segment number is the key).
-- Normalized in a subquery, then cased: Spark can't nest the two SQL functions.
select distinct
    route_no,
    segment_no,
    clean_street_name(normalized_name)                       as street_name
from (
    select
        st_rt_no                                             as route_no,
        seg_no                                               as segment_no,
        normalize_philly_street(street_name)                 as normalized_name
    from penndot_roadway_segments
    where street_name is not null
)
