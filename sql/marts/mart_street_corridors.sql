-- Street-level (corridor) volumes from segments counted in 2023-2024, by count
-- year. Stores length-weighted sums so the app can combine years correctly:
-- weighted avg ADT = sum(adt_x_miles) / sum(miles).
select
    street_name,
    count_year,
    count(*)                         as segments,
    sum(length_mi)                   as miles,
    sum(adt * length_mi)             as adt_x_miles,
    max(adt)                         as max_adt,
    max(pm_peak_volume)              as max_pm_peak_volume
from dim_street_segment
where is_recent_count
group by street_name, count_year
