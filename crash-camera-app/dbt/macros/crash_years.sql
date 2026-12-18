{#
  One row per year of crash data (dbt vars first_crash_year..last_crash_year), as a
  subquery: `from {{ crash_years() }} as years`.
#}
{% macro crash_years() %}
    (
        select
            explode(sequence({{ var('first_crash_year') }}, {{ var('last_crash_year') }})) as crash_year
    )
{% endmacro %}
