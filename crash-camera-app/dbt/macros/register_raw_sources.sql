{#
  Point an external table at each raw Parquet path declared in _sources.yml
  (data/raw/<path>). Recreated every run so new downloads and columns are picked
  up; dropping an external table never deletes its files.
#}
{% macro register_raw_sources() %}
  {% if execute %}
    {% set raw_dir = env_var('RAW_DIR', '/app/data/raw') %}
    {% do run_query('create schema if not exists raw') %}
    {% for node in graph.sources.values() if node.source_name == 'raw' %}
      {% set table = 'raw.' ~ node.name %}
      {% do run_query('drop table if exists ' ~ table) %}
      {% do run_query("create table " ~ table ~ " using parquet location '" ~ raw_dir ~ "/" ~ node.meta.path ~ "'") %}
      {% if node.meta.partitioned %}
        {% do run_query('msck repair table ' ~ table) %}
      {% endif %}
    {% endfor %}
  {% endif %}
  select 1
{% endmacro %}
