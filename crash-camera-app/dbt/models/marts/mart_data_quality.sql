-- Crashes per year and how many have no coordinates (those can't be matched to a site).
select
    crash_year
    , cast(count(*) as int)                                   as crashes
    , cast(count_if(not has_coordinates) as int)              as crashes_without_coordinates
    , round(count_if(not has_coordinates) / count(*), 4)      as share_without_coordinates
from {{ ref('int_crashes') }}
group by
    crash_year
