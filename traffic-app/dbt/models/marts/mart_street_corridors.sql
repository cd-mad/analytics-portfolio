-- Street-level (corridor) volumes from segments counted in 2023-2024, by city
-- and count year. Stores length-weighted sums so the app can combine years
-- correctly: weighted avg ADT = sum(adt_x_miles) / sum(miles).
select
    city
    , street_name
    , count_year
    , count(*)                         as segments
    , sum(length_mi)                   as miles
    , sum(adt * length_mi)             as adt_x_miles
    , max(adt)                         as max_adt
from {{ ref('dim_street_segment') }}
where is_recent_count
group by
    city
    , street_name
    , count_year
