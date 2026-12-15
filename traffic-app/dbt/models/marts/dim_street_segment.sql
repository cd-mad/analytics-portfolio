-- One row per street segment in each city, with its most recent volumes and
-- its geometry (list of WGS84 line pieces as JSON). `is_recent_count` marks the
-- dashboard's scope: an actual count taken in 2023-2024.
--   Seattle: SDOT arterial segments (counts; older counts and estimates as context)
--   Philadelphia: PennDOT state-road segments (current AADT, dated by the count behind it)
with segments as (
    select
        'Seattle'                                            as city
        , cast(segment_id as string)                         as segment_id
        , street_name
        , count_date
        , count_year
        , adt
        , awdt
        , am_peak_volume
        , pm_peak_volume
        , volume_source
        , data_quality_raw
        , length_mi
        , is_recent_count
        , paths
    from {{ ref('int_seattle_street_segment') }}
    union all
    select
        'Philadelphia'                                       as city
        , segment_id
        , street_name
        , count_date
        , count_year
        , adt
        , awdt
        , am_peak_volume
        , pm_peak_volume
        , volume_source
        , data_quality_raw
        , length_mi
        , is_recent_count
        , paths
    from {{ ref('int_philly_street_segment') }}
)

select * from segments
