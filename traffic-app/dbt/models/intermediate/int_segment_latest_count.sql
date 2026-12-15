-- For each flow segment, keep the line pieces from the yearly layer that has
-- its most recent count (ties go to the later layer). Loading several yearly
-- layers therefore never double counts a segment.
with layer_counts as (
    select
        layer_year
        , segment_id
        , max(count_date)                                    as count_date
    from {{ ref('stg_sdot_arterial_volumes') }}
    group by
        layer_year
        , segment_id
),

ranked as (
    select
        *
        , row_number() over (
            partition by segment_id
            order by count_date desc nulls last, layer_year desc
        )                                                    as rn
    from layer_counts
)

select s.*
from {{ ref('stg_sdot_arterial_volumes') }} s
join ranked r
    on  s.segment_id = r.segment_id
    and s.layer_year = r.layer_year
where r.rn = 1
