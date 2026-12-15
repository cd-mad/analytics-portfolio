{#
  'NE 45TH ST' -> 'NE 45th St'; 'A ST,B AVE' -> 'A St, B Ave'.
  Title case, but compass directions and travel-direction suffixes stay upper
  case (NE, NW, SE, SW, EB, WB, NB, SB). Whole words only: 'Seneca' stays 'Seneca'.
  Used by every model that shows a street name, so names match across sources.
#}
{% macro clean_street_name(name) %}
    regexp_replace(regexp_replace(regexp_replace(regexp_replace(
    regexp_replace(regexp_replace(regexp_replace(regexp_replace(
        initcap(regexp_replace(trim({{ name }}), ',\\s*', ', ')),
        '\\bNe\\b', 'NE'), '\\bNw\\b', 'NW'), '\\bSe\\b', 'SE'), '\\bSw\\b', 'SW'),
        '\\bEb\\b', 'EB'), '\\bWb\\b', 'WB'), '\\bNb\\b', 'NB'), '\\bSb\\b', 'SB')
{% endmacro %}
