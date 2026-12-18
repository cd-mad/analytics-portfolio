{#
  BTS writes every value as text: "1.00" for flags, "-5.00" for minutes, "" when missing.
  Spark's ANSI casts reject "" and reject "1.00" as an int, so blank becomes null first and
  the text goes through double: to_number('depdelay', 'int').
#}
{% macro to_number(column, type='double') %}
    cast(cast(nullif(trim({{ column }}), '') as double) as {{ type }})
{% endmacro %}

{# A BTS 0/1 flag ("0.00" / "1.00") as a boolean; blank stays null. #}
{% macro to_flag(column) %}
    ({{ to_number(column) }} = 1)
{% endmacro %}

{#
  A local clock time written "hhmm" (e.g. "0745", "2400") as minutes after midnight.
  BTS writes midnight at the end of a day as "2400"; it becomes 0.
#}
{% macro hhmm_to_minutes(column) %}
    (
        (cast(floor({{ to_number(column, 'int') }} / 100) as int) * 60 + {{ to_number(column, 'int') }} % 100) % 1440
    )
{% endmacro %}
