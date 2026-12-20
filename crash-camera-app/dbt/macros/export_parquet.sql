{#
  Post-hook for marts: write the finished table as plain Parquet to
  data/marts/<model>/ (one file), which the Dash app reads with pandas.
#}
{% macro export_parquet() %}
  insert overwrite directory '{{ env_var("MARTS_DIR", "/app/data/marts") }}/{{ this.identifier }}'
  using parquet
  select /*+ COALESCE(1) */ * from {{ this }}
{% endmacro %}
