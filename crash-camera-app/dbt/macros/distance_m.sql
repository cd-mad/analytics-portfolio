{#
  Great-circle (haversine) distance in meters between two latitude/longitude points,
  as a SQL expression. Earth's mean radius: 6,371,008.8 m.
#}
{% macro distance_m(lat1, lon1, lat2, lon2) %}
    2 * 6371008.8 * asin(sqrt(
        power(sin(radians({{ lat2 }} - {{ lat1 }}) / 2), 2)
        + cos(radians({{ lat1 }})) * cos(radians({{ lat2 }}))
          * power(sin(radians({{ lon2 }} - {{ lon1 }}) / 2), 2)
    ))
{% endmacro %}
