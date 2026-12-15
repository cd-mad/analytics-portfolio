"""Build a standalone HTML preview of a QuackOSM GeoParquet file.

Queries the Parquet with DuckDB and writes one HTML page with:
feature counts by OSM element and geometry type, a map of a random sample,
the most common tag keys, top values for the main keys, and sample rows.

Writes data/preview/<name>.html (open it in a browser; the map needs internet
for Leaflet and basemap tiles).

Usage:
    uv run python scripts/build_preview.py --parquet data/raw/pennsylvania.parquet
"""

import argparse
import html
import json
from datetime import date
from pathlib import Path

import duckdb

from osm_app.config import PREVIEW_DIR, RAW_DIR

MAP_SAMPLE = 4000
SAMPLE_ROWS = 50
TOP_KEYS = 25
TOP_VALUES = 10
VALUE_KEYS = [
    "highway",
    "building",
    "amenity",
    "landuse",
    "natural",
    "shop",
    "leisure",
    "waterway",
    "railway",
]
# Tag keys that are bookkeeping, not features; left out of the top keys table.
SKIP_KEYS = ("source", "tiger:", "gnis:", "addr:", "name:", "ref:", "note", "fixme", "attribution")
GEOM_KIND = """
    case
        when ST_GeometryType(geometry) in ('POINT', 'MULTIPOINT') then 'Point'
        when ST_GeometryType(geometry) in ('LINESTRING', 'MULTILINESTRING') then 'Line'
        when ST_GeometryType(geometry) in ('POLYGON', 'MULTIPOLYGON') then 'Polygon'
        else 'Other'
    end
"""


def query(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict]:
    rel = con.sql(sql)
    return [dict(zip(rel.columns, row, strict=True)) for row in rel.fetchall()]


def collect(parquet: Path) -> dict:
    con = duckdb.connect()
    con.sql("install spatial; load spatial")
    con.sql(f"create view osm as select * from read_parquet('{parquet.as_posix()}')")

    total = con.sql("select count(*) from osm").fetchall()[0][0]

    by_element = query(
        con,
        """
        select
            split_part(feature_id, '/', 1) as element
            , count(*) as features
        from osm
        group by all
        order by features desc
        """,
    )

    by_geom = query(
        con,
        f"""
        select
            {GEOM_KIND} as kind
            , count(*) as features
        from osm
        group by all
        order by features desc
        """,
    )

    skip = " and ".join(f"not starts_with(key, '{k}')" for k in SKIP_KEYS)
    top_keys = query(
        con,
        f"""
        select
            key
            , count(*) as features
        from (select unnest(map_keys(tags)) as key from osm)
        where {skip}
        group by all
        order by features desc
        limit {TOP_KEYS}
        """,
    )

    top_values = {}
    for key in VALUE_KEYS:
        top_values[key] = query(
            con,
            f"""
            select
                tags['{key}'] as value
                , count(*) as features
            from osm
            where tags['{key}'] is not null
            group by all
            order by features desc
            limit {TOP_VALUES}
            """,
        )

    key_totals = dict(
        con.sql(
            "select key, count(*) from (select unnest(map_keys(tags)) as key from osm) "
            f"where key in ({', '.join(repr(k) for k in VALUE_KEYS)}) group by all"
        ).fetchall()
    )

    map_sample = query(
        con,
        f"""
        select
            feature_id
            , {GEOM_KIND} as kind
            , coalesce(
                tags['name']
                , {" , ".join(f"case when tags['{k}'] is not null then '{k}=' || tags['{k}'] end" for k in VALUE_KEYS)}
                , ''
            ) as label
            , ST_AsGeoJSON(ST_SimplifyPreserveTopology(geometry, 0.00005)) as geojson
            , round(ST_X(ST_PointOnSurface(geometry)), 5) as lon
            , round(ST_Y(ST_PointOnSurface(geometry)), 5) as lat
        from osm
        using sample reservoir({MAP_SAMPLE} rows) repeatable (42)
        """,
    )

    sample_rows = query(
        con,
        f"""
        select
            feature_id
            , {GEOM_KIND} as kind
            , map_entries(tags) as tags
            , round(ST_X(ST_Centroid(geometry)), 5) as lon
            , round(ST_Y(ST_Centroid(geometry)), 5) as lat
        from osm
        using sample reservoir({SAMPLE_ROWS} rows) repeatable (7)
        order by feature_id
        """,
    )

    return {
        "total": total,
        "by_element": by_element,
        "by_geom": by_geom,
        "top_keys": top_keys,
        "top_values": top_values,
        "key_totals": key_totals,
        "map_sample": map_sample,
        "sample_rows": sample_rows,
    }


def fmt(n: int) -> str:
    return f"{n:,}"


def pct(n: int, total: int) -> str:
    share = 100 * n / total
    return f"{share:.1f}%" if share >= 0.1 else "<0.1%"


def bar_rows(rows: list[dict], label_col: str, total: int, max_n: int) -> str:
    out = []
    for r in rows:
        width = 100 * r["features"] / max_n
        out.append(
            f"<tr><td class='label'><code>{html.escape(str(r[label_col]))}</code></td>"
            f"<td class='bar-cell'><div class='bar' style='width:{width:.1f}%'></div></td>"
            f"<td class='num'>{fmt(r['features'])}</td>"
            f"<td class='num muted'>{pct(r['features'], total)}</td></tr>"
        )
    return "\n".join(out)


def osm_link(feature_id: str) -> str:
    return f"https://www.openstreetmap.org/{feature_id}"


def render(parquet: Path, data: dict) -> str:
    total = data["total"]
    element_names = {"node": "Nodes", "way": "Ways", "relation": "Relations"}
    geom_names = {"Point": "Points", "Line": "Lines", "Polygon": "Polygons", "Other": "Other"}

    element_tiles = "".join(
        f"<div class='tile'><div class='tile-label'>{element_names.get(r['element'], r['element'])}</div>"
        f"<div class='tile-value'>{fmt(r['features'])}</div>"
        f"<div class='tile-sub'>{pct(r['features'], total)} of features</div></div>"
        for r in data["by_element"]
    )
    geom_counts = {r["kind"]: r["features"] for r in data["by_geom"]}
    geom_tiles = "".join(
        f"<div class='tile'><div class='tile-label'><span class='swatch {k.lower()}'></span>{geom_names[k]}</div>"
        f"<div class='tile-value'>{fmt(n)}</div>"
        f"<div class='tile-sub'>{pct(n, total)} of features</div></div>"
        for k, n in geom_counts.items()
    )

    keys_table = bar_rows(data["top_keys"], "key", total, data["top_keys"][0]["features"])

    value_cards = []
    for key, rows in data["top_values"].items():
        if not rows:
            continue
        key_total = data["key_totals"].get(key, 0)
        value_cards.append(
            f"<div class='card'><h3><code>{key}</code></h3>"
            f"<p class='muted small'>{fmt(key_total)} features have this tag; share is of those</p>"
            f"<table class='bars'><tbody>{bar_rows(rows, 'value', key_total, rows[0]['features'])}</tbody></table></div>"
        )

    sample_html = []
    for r in data["sample_rows"]:
        chips = "".join(
            f"<span class='chip'><b>{html.escape(t['key'])}</b>={html.escape(str(t['value']))}</span>"
            for t in sorted(r["tags"], key=lambda t: t["key"])
        )
        sample_html.append(
            f"<tr><td><a href='{osm_link(r['feature_id'])}' target='_blank' rel='noopener'>"
            f"<code>{r['feature_id']}</code></a></td>"
            f"<td>{r['kind']}</td><td class='num'>{r['lat']}, {r['lon']}</td><td class='tags'>{chips}</td></tr>"
        )

    features = [
        {
            "type": "Feature",
            "geometry": json.loads(r["geojson"]),
            "properties": {
                "id": r["feature_id"],
                "kind": r["kind"],
                "label": r["label"],
                "lat": r["lat"],
                "lon": r["lon"],
            },
        }
        for r in data["map_sample"]
    ]
    geojson = json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":"))
    size_mb = parquet.stat().st_size / 2**20
    sample_kinds = {}
    for r in data["map_sample"]:
        sample_kinds[r["kind"]] = sample_kinds.get(r["kind"], 0) + 1

    legend = "".join(
        f"<span class='legend-item'><span class='swatch {k.lower()}'></span>{geom_names[k]} ({fmt(n)})</span>"
        for k, n in sorted(sample_kinds.items(), key=lambda kv: -kv[1])
    )

    return TEMPLATE.format(
        title=f"{parquet.stem.title()} OpenStreetMap preview",
        parquet=html.escape(parquet.name),
        size_mb=f"{size_mb:,.0f}",
        today=date.today().isoformat(),
        total=fmt(total),
        element_tiles=element_tiles,
        geom_tiles=geom_tiles,
        map_sample=fmt(len(features)),
        legend=legend,
        keys_table=keys_table,
        top_keys=TOP_KEYS,
        value_cards="\n".join(value_cards),
        sample_count=len(data["sample_rows"]),
        sample_rows="\n".join(sample_html),
        geojson=geojson,
    )


TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
:root {{
  color-scheme: light;
  --surface-0: #f6f6f4; --surface-1: #ffffff; --border: #e3e3e0;
  --text-primary: #1f1f1f; --text-secondary: #6b6b6b;
  --series-1: #257de0; --series-2: #f47230; --series-3: #00b894;
  --link: #1b64be;
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    color-scheme: dark;
    --surface-0: #111111; --surface-1: #191919; --border: #2e2e2e;
    --text-primary: #efefef; --text-secondary: #9c9c9c;
    --series-1: #338ced; --series-2: #e76624; --series-3: #00a888;
    --link: #84b9f3;
  }}
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font: 14px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif;
  background: var(--surface-0); color: var(--text-primary); }}
main {{ max-width: 1180px; margin: 0 auto; padding: 32px 24px 64px; }}
h1 {{ font-size: 26px; margin: 0 0 4px; font-weight: 650; }}
h2 {{ font-size: 18px; margin: 40px 0 4px; font-weight: 600; }}
h3 {{ font-size: 15px; margin: 0 0 2px; font-weight: 600; }}
a {{ color: var(--link); }}
code {{ font: 12.5px/1.4 ui-monospace, "Cascadia Mono", Consolas, monospace; }}
.muted {{ color: var(--text-secondary); }}
.small {{ font-size: 12.5px; margin: 0 0 10px; }}
.lede {{ color: var(--text-secondary); margin: 0 0 8px; max-width: 760px; }}
.section-note {{ color: var(--text-secondary); margin: 0 0 14px; max-width: 760px; }}
.tiles {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 12px; margin-top: 12px; }}
.tile, .card {{ background: var(--surface-1); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }}
.tile.hero {{ grid-column: span 2; }}
.tile-label {{ color: var(--text-secondary); font-size: 12.5px; display: flex; align-items: center; gap: 6px; }}
.tile-value {{ font-size: 24px; font-weight: 650; font-variant-numeric: tabular-nums; }}
.tile.hero .tile-value {{ font-size: 32px; }}
.tile-sub {{ color: var(--text-secondary); font-size: 12px; }}
.swatch {{ display: inline-block; width: 10px; height: 10px; border-radius: 3px; }}
.swatch.point {{ background: var(--series-1); }}
.swatch.line {{ background: var(--series-2); }}
.swatch.polygon {{ background: var(--series-3); }}
.swatch.other {{ background: #b4b4b4; }}
#map {{ height: 560px; border-radius: 10px; border: 1px solid var(--border); }}
.legend {{ display: flex; gap: 18px; flex-wrap: wrap; margin: 0 0 10px; font-size: 13px; }}
.legend-item {{ display: flex; align-items: center; gap: 6px; }}
table {{ border-collapse: collapse; width: 100%; }}
td, th {{ padding: 5px 8px; text-align: left; vertical-align: top; }}
th {{ font-size: 12px; color: var(--text-secondary); font-weight: 600; border-bottom: 1px solid var(--border); }}
.bars td {{ vertical-align: middle; }}
.bars tr:hover td {{ background: color-mix(in srgb, var(--series-1) 8%, transparent); }}
.bars .label {{ width: 30%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 220px; }}
.bar-cell {{ width: 50%; }}
.bar {{ height: 14px; background: var(--series-1); border-radius: 0 4px 4px 0; min-width: 2px; }}
.num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
.cards {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 12px; }}
.sample td {{ border-bottom: 1px solid var(--border); }}
.tags {{ display: flex; flex-wrap: wrap; gap: 4px; }}
.chip {{ font: 12px/1.4 ui-monospace, "Cascadia Mono", Consolas, monospace; background: var(--surface-0);
  border: 1px solid var(--border); border-radius: 6px; padding: 1px 6px; }}
.chip b {{ font-weight: 600; }}
.table-wrap {{ background: var(--surface-1); border: 1px solid var(--border); border-radius: 10px; padding: 6px 8px; overflow-x: auto; }}
footer {{ margin-top: 48px; color: var(--text-secondary); font-size: 12.5px; }}
.leaflet-container {{ background: var(--surface-1); font: inherit; }}
</style>
</head>
<body>
<main>
<h1>{title}</h1>
<p class="lede">Source: Geofabrik extract, converted with QuackOSM to <code>{parquet}</code> ({size_mb} MB).
Each row is one tagged OSM feature with its geometry and all its tags. Untagged nodes, which only
supply the corner points of ways, are not included. Built {today}.</p>

<h2>Feature counts</h2>
<p class="section-note">By OSM element type (top row) and by the geometry QuackOSM built for it (bottom row).
Closed ways like buildings become polygons; relations become multipolygons or lines.</p>
<div class="tiles">
  <div class="tile hero"><div class="tile-label">Total features</div><div class="tile-value">{total}</div>
  <div class="tile-sub">rows in the Parquet file</div></div>
  {element_tiles}
</div>
<div class="tiles">{geom_tiles}</div>

<h2>Map of a random sample</h2>
<p class="section-note">{map_sample} features picked at random, so the map shows the mix of the data,
not every feature. Each one is a dot at its center; zoom in to city level to see the shapes of lines
and polygons. Hover for the feature's name or main tag; click to open it on openstreetmap.org.</p>
<div class="legend">{legend}</div>
<div id="map"></div>

<h2>Most common tag keys</h2>
<p class="section-note">Number of features that have each tag key, top {top_keys}. Bookkeeping keys
(<code>source</code>, <code>tiger:*</code>, <code>gnis:*</code>, <code>addr:*</code>, <code>name:*</code>, notes)
are left out. Share is of all features.</p>
<div class="table-wrap"><table class="bars">
<thead><tr><th>Key</th><th></th><th class="num">Features</th><th class="num">Share</th></tr></thead>
<tbody>{keys_table}</tbody></table></div>

<h2>Top values for main keys</h2>
<p class="section-note">The most common values of the keys that describe what a feature is.</p>
<div class="cards">{value_cards}</div>

<h2>Sample rows</h2>
<p class="section-note">{sample_count} random rows as stored. Location is the geometry's center point.</p>
<div class="table-wrap"><table class="sample">
<thead><tr><th>feature_id</th><th>Geometry</th><th class="num">Lat, lon</th><th>tags</th></tr></thead>
<tbody>{sample_rows}</tbody></table></div>

<footer>Map data &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>,
available under the Open Database License (ODbL). Basemap &copy; Esri.</footer>
</main>
<script>
const data = {geojson};
const css = getComputedStyle(document.documentElement);
const color = k => css.getPropertyValue({{Point: '--series-1', Line: '--series-2', Polygon: '--series-3'}}[k] || '--text-secondary').trim() || '#b4b4b4';
const dark = matchMedia('(prefers-color-scheme: dark)').matches;
const map = L.map('map', {{ preferCanvas: true }});
// Esri's gray canvas tiles need no API key; they stop at zoom 16, beyond that Leaflet scales them.
L.tileLayer(`https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/${{dark ? 'World_Dark_Gray_Base' : 'World_Light_Gray_Base'}}/MapServer/tile/{{z}}/{{y}}/{{x}}`, {{
  attribution: 'Map data &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &middot; Basemap &copy; Esri, HERE, Garmin',
  maxNativeZoom: 16, maxZoom: 19
}}).addTo(map);
const esc = s => String(s).replace(/[&<>"]/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}})[c]);
const ring = css.getPropertyValue('--surface-1').trim();
const bind = (layer, p) => {{
  layer.bindTooltip(`<b>${{esc(p.label || '(no name)')}}</b><br><code>${{esc(p.id)}}</code> &middot; ${{p.kind}}`, {{ sticky: true }});
  layer.on('click', () => window.open('https://www.openstreetmap.org/' + p.id, '_blank', 'noopener'));
}};
// Zoomed out, every feature is a dot at its center so small buildings and short roads stay visible
// and the colors show the real mix. Zoomed in (SHAPE_ZOOM+), lines and polygons switch to their shapes.
const SHAPE_ZOOM = 13;
const dots = L.layerGroup(), centerDots = L.layerGroup();
for (const f of data.features) {{
  const p = f.properties;
  const m = L.circleMarker([p.lat, p.lon], {{ radius: 4, weight: 1, color: ring, fillColor: color(p.kind), fillOpacity: 0.9 }});
  bind(m, p);
  (p.kind === 'Point' ? dots : centerDots).addLayer(m);
}}
const shapes = L.geoJSON({{ type: 'FeatureCollection', features: data.features.filter(f => f.properties.kind !== 'Point') }}, {{
  style: f => ({{ color: color(f.properties.kind), weight: 2, fillOpacity: 0.25 }}),
  onEachFeature: (f, layer) => bind(layer, f.properties)
}});
dots.addTo(map);
const syncLayers = () => {{
  const close = map.getZoom() >= SHAPE_ZOOM;
  if (close) {{ map.removeLayer(centerDots); shapes.addTo(map); }}
  else {{ map.removeLayer(shapes); centerDots.addTo(map); }}
}};
map.on('zoomend', syncLayers);
// Fit to the sample, not the file's full extent: a few features reach well past the state line.
map.fitBounds(L.latLngBounds(data.features.map(f => [f.properties.lat, f.properties.lon])), {{ padding: [16, 16] }});
syncLayers();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--parquet", type=Path, default=RAW_DIR / "pennsylvania.parquet")
    args = parser.parse_args()
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    out = PREVIEW_DIR / f"{args.parquet.stem}.html"
    out.write_text(render(args.parquet, collect(args.parquet)), encoding="utf-8")
    print(f"Wrote {out} ({out.stat().st_size / 2**20:.1f} MB)")
