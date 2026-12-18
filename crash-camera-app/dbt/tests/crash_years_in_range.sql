-- Every crash falls in the years the project covers (dbt_project.yml vars).
select
    crn
    , crash_year
from {{ ref('int_crashes') }}
where
    crash_year < {{ var('first_crash_year') }}
    or crash_year > {{ var('last_crash_year') }}
