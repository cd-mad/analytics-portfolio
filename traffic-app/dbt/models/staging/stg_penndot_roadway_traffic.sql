-- PennDOT state-road traffic segments in Philadelphia: current AADT and the
-- date of the count it is based on. On divided roads each direction is its
-- own segment with its own volume (direction N/S/E/W); B = both directions
-- on one undivided segment, O = one-way.
select
    rmstraffic_lrs_key                                       as segment_id,
    st_rt_no                                                 as route_no,
    seg_bgn                                                  as segment_no,
    dir_ind                                                  as direction,
    nullif(cur_aadt, 0)                                      as adt,
    try_to_date(vol_cnt_date, 'yyyyMMdd')                    as count_date,  -- '00000000' = no count on file
    year(try_to_date(vol_cnt_date, 'yyyyMMdd'))              as count_year,
    type_of_cnt                                              as count_type_code,
    seg_lngth_feet                                           as length_ft,
    paths_json
from {{ source('raw', 'penndot_roadway_traffic') }}
