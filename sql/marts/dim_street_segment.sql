-- One row per arterial flow segment with its most recent volumes and its
-- geometry (list of WGS84 line pieces as JSON). `is_recent_count` marks the
-- dashboard's scope: an actual count taken in 2023-2024 (not an estimate or an
-- older count carried forward).
select
    segment_id,
    max(street_name)                       as street_name,
    max(count_date)                        as count_date,
    max(count_year)                        as count_year,
    max(adt)                               as adt,
    max(awdt)                              as awdt,
    max(am_peak_volume)                    as am_peak_volume,
    max(pm_peak_volume)                    as pm_peak_volume,
    max(volume_source)                     as volume_source,
    max(data_quality_raw)                  as data_quality_raw,
    max(layer_year)                        as source_layer_year,
    round(sum(length_ft) / 5280, 3)        as length_mi,
    count(*)                               as line_pieces,
    -- data-quality check: pieces of one segment should carry identical volumes
    count(distinct coalesce(adt, -1)) = 1  as pieces_consistent,
    max(volume_source) = 'Count'
        and max(count_year) between 2023 and 2024
        and max(adt) is not null           as is_recent_count,
    collect_list(paths_json)               as paths
from int_segment_latest_count
group by segment_id
