"""Street traffic volumes dashboard for Seattle and Philadelphia (counts from 2023-2024).

Reads marts built by scripts/build_marts.py.
Run with:  uv run python app/app.py   ->  http://127.0.0.1:8050
"""

import json
import math
import os
import re

import dash_bootstrap_components as dbc
import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, dash_table, dcc, html

from traffic_app.config import MARTS_DIR

# Matches app/assets/style.css (--ink, --muted, --rule)
TEXT_PRIMARY, TEXT_SECONDARY, GRID = "#1d232b", "#5f6b7a", "#e3e7ec"
FONT = {"color": TEXT_PRIMARY, "family": "'Public Sans', system-ui, sans-serif", "size": 13}
HOVER = {"bgcolor": "#ffffff", "bordercolor": GRID, "font": {"color": TEXT_PRIMARY, "family": FONT["family"]}}
# Categorical slots 1 and 2 of the validated palette, for weekday vs weekend
DAY_TYPE_COLORS = {"Weekday": "#257de0", "Weekend": "#f47230"}
CONTEXT_GRAY = "#b4b4b4"
# Traffic-map ramp, green (light traffic) -> red (heavy). The middle steps are
# amber/orange rather than pale yellow so they stay visible on the light basemap.
# Green and red are hard to tell apart with red-green color blindness, so line
# width grows with volume as a second cue, and hover/tables give exact values.
VOLUME_BINS = [
    (0, 5_000, "Under 5,000", "#1a9641", 2.0),
    (5_000, 10_000, "5,000–10,000", "#8cbf26", 2.5),
    (10_000, 20_000, "10,000–20,000", "#f2b701", 3.0),
    (20_000, 30_000, "20,000–30,000", "#e8601c", 3.5),
    (30_000, math.inf, "30,000 or more", "#b2182b", 4.5),
]
# Per-city text and map view. Seattle: SDOT arterial counts. Philadelphia: PennDOT
# state-road volumes (map) and DVRPC counts (hour of day).
CITIES = {
    "Seattle": {
        "view": {"lat": 47.612, "lon": -122.335, "zoom": 10.1},
        "title": "Seattle arterial traffic volumes, 2023–2024",
        "subtitle": "How many vehicles use each city arterial on an average day, from traffic counts by ",
        "sources": [
            (
                "Seattle Department of Transportation",
                "https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/2024_Arterial_Traffic_Volumes/FeatureServer",
            )
        ],
        "network": "arterial",
        "context_label": "Older count or estimate",
        "map_note": (
            "Each line is an arterial segment colored by its average daily traffic, from SDOT counts taken in "
            "2023–2024. Segments whose latest count is older, or is an SDOT estimate, are hidden unless you turn "
            'on "Show other counts and estimates." Hover a segment for its weekday volume and how many vehicles passed in its busiest '
            "morning and evening hour."
        ),
        "hour_note": "Average vehicles in each hour of the day at SDOT count locations (week-long counts, both "
        "directions combined).",
    },
    "Philadelphia": {
        "view": {"lat": 39.995, "lon": -75.135, "zoom": 10.0},
        "title": "Philadelphia traffic volumes, 2023–2024",
        "subtitle": "How many vehicles use each state road on an average day, from traffic counts by ",
        "sources": [
            (
                "PennDOT",
                "https://gis.penndot.pa.gov/gis/rest/services/opendata/roadwaytraffic/MapServer",
            ),
            ("DVRPC", "https://www.dvrpc.org/webmaps/trafficcounts/"),
        ],
        "network": "state road",
        "context_label": "Counted outside 2023–2024",
        "map_note": (
            "Each line is a PennDOT state-road segment (Roosevelt Blvd, Broad St, I-95 and other state routes; "
            "city-owned streets aren't covered), colored by PennDOT's current average daily traffic, shown where "
            "it rests on a count taken in 2023–2024. On divided roads each direction (NB, SB, EB, WB) is its own "
            'line with its own volume. Turn on "Show other counts and estimates" to see segments counted in other years.'
        ),
        "hour_note": "Average vehicles in each hour of the day at DVRPC count locations (counts of usually 2 "
        "weekdays, both directions combined), which cover city streets as well as state roads. Most locations "
        "were counted in spring, so these profiles lean toward spring traffic.",
    },
}
DEFAULT_CITY = "Seattle"
MAP_HEIGHT, MAP_WIDTH_EST = 620, 1180  # px, for fitting the view to a street
CHART_HEIGHT = 420
ALL_STREETS = "All streets"
YEAR_OPTIONS = {"both": "2023–2024", "2023": "2023", "2024": "2024"}

segments = pd.read_parquet(MARTS_DIR / "dim_street_segment")
corridors = pd.read_parquet(MARTS_DIR / "mart_street_corridors")
hourly = pd.read_parquet(MARTS_DIR / "mart_hourly_profile")
monthly = pd.read_parquet(MARTS_DIR / "mart_monthly_profile")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTH_NAMES = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
# A location-year counts toward the seasonal pattern only when it was counted in
# most months; otherwise a month's level would reflect which places were counted.
YEAR_ROUND_MIN_MONTHS = 10

# Each segment's geometry: list of line pieces, each a list of [lon, lat] paths
segments["lines"] = segments["paths"].map(
    lambda pieces: [path for piece in pieces for path in json.loads(piece)]
)
STREET_OPTIONS = {
    city: [ALL_STREETS, *sorted(g.loc[g["is_recent_count"], "street_name"].unique())]
    for city, g in segments.groupby("city")
}
HOURLY_STREETS = {
    city: [ALL_STREETS, *sorted(g["street_name"].dropna().unique())] for city, g in hourly.groupby("city")
}


def year_round(df: pd.DataFrame) -> pd.DataFrame:
    """Rows of location-years counted in at least YEAR_ROUND_MIN_MONTHS months."""
    months = df.groupby(["location_key", "count_year"])["month"].transform("nunique")
    return df[months >= YEAR_ROUND_MIN_MONTHS]


MONTH_STREETS = {
    city: [ALL_STREETS, *sorted(year_round(g)["street_name"].dropna().unique())]
    for city, g in monthly.groupby("city")
}


def volume_color(adt: float) -> str:
    return next(color for lo, hi, _, color, _ in VOLUME_BINS if lo <= adt < hi)


def peak_label(peak, daily) -> str:
    """'3,408 vehicles (8% of the day)': cars in the single busiest hour."""
    if pd.isna(peak):
        return "–"
    share = f" ({peak / daily:.0%} of the day)" if pd.notna(daily) and daily else ""
    return f"{peak:,.0f} vehicles{share}"


def fmt_int(v) -> str:
    return f"{v:,.0f}" if pd.notna(v) else "–"


def line_coords(df: pd.DataFrame) -> tuple[list, list]:
    """Flatten many polylines into one trace, separated by None gaps."""
    lons, lats = [], []
    for lines in df["lines"]:
        for path in lines:
            lons += [p[0] for p in path] + [None]
            lats += [p[1] for p in path] + [None]
    return lons, lats


def hover_points(df: pd.DataFrame) -> pd.DataFrame:
    """One invisible marker at the middle of each line piece: a hover target
    bigger than the thin line itself."""
    rows = []
    for _, s in df.iterrows():
        for path in s["lines"]:
            lon, lat = path[len(path) // 2]
            rows.append({**s.drop(["lines", "paths"]).to_dict(), "lon": lon, "lat": lat})
    return pd.DataFrame(rows)


def fit_view(df: pd.DataFrame) -> dict:
    lons = [p[0] for lines in df["lines"] for path in lines for p in path]
    lats = [p[1] for lines in df["lines"] for path in lines for p in path]
    lon_span = max(max(lons) - min(lons), 0.004)
    lat_span = max(max(lats) - min(lats), 0.003)
    # Web Mercator in MapLibre: 512px per 360 degrees at zoom 0; latitude stretched by 1/cos(lat)
    stretch = 1 / math.cos(math.radians((min(lats) + max(lats)) / 2))
    zoom_lon = math.log2(MAP_WIDTH_EST * 360 / (512 * lon_span))
    zoom_lat = math.log2(MAP_HEIGHT * 360 / (512 * lat_span * stretch))
    return {
        "lat": (min(lats) + max(lats)) / 2,
        "lon": (min(lons) + max(lons)) / 2,
        "zoom": min(zoom_lon, zoom_lat, 16) - 0.4,
    }


def year_filter(df: pd.DataFrame, year: str) -> pd.DataFrame:
    return df if year == "both" else df[df["count_year"] == int(year)]


def hover_text(r: pd.Series) -> str:
    """Hover lines for one segment; measures a city doesn't publish are left out."""
    date = pd.to_datetime(r["count_date"])
    lines = [f"<b>{r['street_name']}</b>", f"Daily volume: {fmt_int(r['adt'])}"]
    if pd.notna(r["awdt"]):
        lines.append(f"Weekday volume: {fmt_int(r['awdt'])}")
    if pd.notna(r["am_peak_volume"]):
        lines.append(f"Busiest morning hour: {peak_label(r['am_peak_volume'], r['adt'])}")
    if pd.notna(r["pm_peak_volume"]):
        lines.append(f"Busiest evening hour: {peak_label(r['pm_peak_volume'], r['adt'])}")
    when = f"{date:%b %d, %Y}" if pd.notna(date) else "date unknown"
    if r["city"] == "Philadelphia":
        lines.append(f"PennDOT estimate based on a count from {when}")
    elif r["is_recent_count"]:
        lines.append(f"Counted · {when}")
    elif r["volume_source"] == "Estimate":
        lines.append(f"SDOT estimate · {when}")
    else:
        lines.append(f"Older count, outside 2023–2024 · {when}")
    return "<br>".join(lines)


def street_map(shown: pd.DataFrame, context: pd.DataFrame | None, street: str, city: str) -> go.Figure:
    fig = go.Figure()
    dim = street != ALL_STREETS

    if context is not None and not context.empty:
        lons, lats = line_coords(context)
        fig.add_trace(
            go.Scattermap(
                lon=lons,
                lat=lats,
                mode="lines",
                line={"color": CONTEXT_GRAY, "width": 1.5},
                name=CITIES[city]["context_label"],
                hoverinfo="skip",
                showlegend=False,
            )
        )

    for lo, hi, label, color, width in VOLUME_BINS:
        part = shown[(shown["adt"] >= lo) & (shown["adt"] < hi)]
        for is_focus in (False, True) if dim else (True,):
            sub = part[(part["street_name"] == street) == is_focus] if dim else part
            if sub.empty:
                continue
            lons, lats = line_coords(sub)
            fig.add_trace(
                go.Scattermap(
                    lon=lons,
                    lat=lats,
                    mode="lines",
                    line={"color": color, "width": width + (1.5 if dim and is_focus else 0)},
                    opacity=1.0 if is_focus else 0.3,
                    name=label,
                    legendgroup=label,
                    showlegend=False,  # the volume key above the map is the legend
                    hoverinfo="skip",
                )
            )

    pts = hover_points(pd.concat([shown, context]) if context is not None else shown)
    if not pts.empty:
        fig.add_trace(
            go.Scattermap(
                lon=pts["lon"],
                lat=pts["lat"],
                mode="markers",
                marker={"size": 16, "color": "rgba(0,0,0,0)"},  # invisible hover target
                hovertext=pts.apply(hover_text, axis=1),
                hovertemplate="%{hovertext}<extra></extra>",
                showlegend=False,
            )
        )

    view = CITIES[city]["view"]
    if dim and not shown[shown["street_name"] == street].empty:
        view = fit_view(shown[shown["street_name"] == street])
    fig.update_layout(
        map={
            "style": "carto-positron",
            "center": {"lat": view["lat"], "lon": view["lon"]},
            "zoom": view["zoom"],
        },
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        height=MAP_HEIGHT,
        font=FONT,
        hoverlabel=HOVER,
        uirevision=f"{city}|{street}",  # keep the user's pan/zoom unless the city or street changes
    )
    return fig


def hour_label(h: int) -> str:
    """0 -> '12–1 AM', 11 -> '11 AM–12 PM', 23 -> '11 PM–12 AM'."""

    def clock(x: int) -> tuple[int, str]:
        return (x % 12 or 12, "AM" if x % 24 < 12 else "PM")

    (a, pa), (b, pb) = clock(h), clock(h + 1)
    return f"{a}–{b} {pb}" if pa == pb else f"{a} {pa}–{b} {pb}"


HOUR_LABELS = [hour_label(h) for h in range(24)]


def hourly_chart(street: str, year: str, city: str) -> tuple[go.Figure, str, list]:
    h = hourly[hourly["city"] == city]
    h = h if year == "both" else h[h["count_year"] == int(year)]
    if street != ALL_STREETS:
        h = h[h["street_name"] == street]
    fig = go.Figure()
    fig.update_layout(
        template="plotly_white",
        height=CHART_HEIGHT,
        margin={"l": 0, "r": 8, "t": 36, "b": 0},
        font=FONT,
        hoverlabel=HOVER,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hovermode="x unified",
        legend={"orientation": "h", "x": 0, "y": 1.1, "font": {"color": TEXT_PRIMARY}},
        # Categorical hour axis so the unified hover header reads '4–5 PM';
        # ticks every 3 hours show the hour's start
        xaxis={
            "type": "category",
            "categoryorder": "array",
            "categoryarray": HOUR_LABELS,
            "tickvals": HOUR_LABELS[::3],
            "ticktext": ["12 AM", "3 AM", "6 AM", "9 AM", "12 PM", "3 PM", "6 PM", "9 PM"],
            "showgrid": False,
            "title": None,
        },
        yaxis={
            "gridcolor": GRID,
            "tickformat": ",.0f",
            "title": {"text": "Vehicles per hour", "font": {"color": TEXT_SECONDARY}},
            "rangemode": "tozero",
        },
    )
    if h.empty:
        scope = f" in {year}" if year != "both" else ""
        fig.add_annotation(
            text=f"No hourly counts for {street}{scope}", showarrow=False, font={"color": TEXT_SECONDARY}
        )
        return fig, "", []

    # Each count location (and year) weighs the same: average the location profiles
    profile = h.groupby(["day_type", "hour"])["avg_vehicles"].mean().unstack("day_type")
    for day_type, color in DAY_TYPE_COLORS.items():
        if day_type not in profile:
            continue
        y = profile[day_type]
        fig.add_trace(
            go.Scatter(
                x=[HOUR_LABELS[x] for x in profile.index],
                y=y,
                mode="lines",
                name=day_type,
                line={"color": color, "width": 2},
                hovertemplate=f"{day_type}: %{{y:,.0f}} vehicles<extra></extra>",
            )
        )
        peak = int(y.idxmax())  # dot on the peak hour; the summary line names it
        fig.add_trace(
            go.Scatter(
                x=[HOUR_LABELS[peak]],
                y=[y[peak]],
                mode="markers",
                marker={"color": color, "size": 9, "line": {"color": "#ffffff", "width": 2}},
                hoverinfo="skip",
                showlegend=False,
            )
        )

    locations = h["location_key"].nunique()
    weekend_locations = h.loc[h["day_type"] == "Weekend", "location_key"].nunique()
    days = h[h["hour"] == 0]["days"].sum()
    parts = []
    for day_type in DAY_TYPE_COLORS:
        if day_type in profile:
            y = profile[day_type]
            parts.append(
                f"{day_type if not parts else day_type.lower()} traffic peaks {hour_label(int(y.idxmax()))} "
                f"at {y.max():,.0f} vehicles per hour"
            )
    where = (
        "a typical count location citywide"
        if street == ALL_STREETS
        else f"a typical count location on {street}"
    )
    summary = (
        f"{'; '.join(parts)}, at {where}. Average of {locations:,} count "
        f"location{'s' if locations != 1 else ''} and {days:,} counted days (holidays excluded)."
    )
    if 0 < weekend_locations < locations / 2:
        summary += (
            f" Only {weekend_locations:,} of them include weekend days, so the weekend line is rougher."
        )
    rows = [
        {
            "hour": hour_label(int(x)),
            **{
                d: round(float(profile.loc[x, d]))
                for d in DAY_TYPE_COLORS
                if d in profile and pd.notna(profile.loc[x, d])
            },
        }
        for x in profile.index
    ]
    return fig, summary, rows


def kpi(label: str, value: str, note: str = "") -> html.Div:
    return html.Div(
        [
            html.Div(label, className="kpi-label"),
            html.Div(value, className="kpi-value"),
            html.Div(note, className="kpi-note"),
        ],
        className="kpi",
    )


def volume_key(city: str, show_context: bool) -> list:
    """The map's legend, drawn above it: each swatch is as thick as its line on the map."""
    items = [
        html.Span(
            [html.Span(className="swatch", style={"background": color, "height": f"{width + 2}px"}), label],
            className="key-item",
        )
        for _, _, label, color, width in VOLUME_BINS
    ]
    if show_context:
        items.append(
            html.Span(
                [
                    html.Span(className="swatch", style={"background": CONTEXT_GRAY, "height": "3px"}),
                    CITIES[city]["context_label"],
                ],
                className="key-item key-context",
            )
        )
    return [html.Span("Vehicles per day", className="key-title"), *items]


def month_axis_figure(height: int = 340) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin={"l": 0, "r": 8, "t": 16, "b": 0},
        font=FONT,
        hoverlabel=HOVER,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        xaxis={
            "type": "category",
            "categoryorder": "array",
            "categoryarray": MONTHS,
            "showgrid": False,
            "title": None,
        },
    )
    return fig


def monthly_chart(street: str, year: str, city: str) -> tuple[go.Figure, str, list]:
    m = monthly[monthly["city"] == city]
    m = m if year == "both" else m[m["count_year"] == int(year)]
    rounded = year_round(m)
    if rounded.empty:
        return seasonal_bias_note(m, city)
    if street != ALL_STREETS:
        rounded = rounded[rounded["street_name"] == street]

    # Seasonal index: each location-year's month relative to its own average month
    # (100 = typical), then averaged over locations so busy streets don't dominate.
    base = rounded.groupby(["location_key", "count_year"])["avg_daily_vehicles"].transform("mean")
    rounded = rounded.assign(index=rounded["avg_daily_vehicles"] / base * 100)
    by_month = (
        rounded.groupby("month")
        .agg(
            index=("index", "mean"),
            vehicles=("avg_daily_vehicles", "mean"),
            locations=("location_key", "nunique"),
        )
        .reindex(range(1, 13))
    )
    fig = month_axis_figure()
    fig.add_hline(y=100, line={"color": "#9aa5b1", "width": 1, "dash": "dot"})
    fig.add_trace(
        go.Scatter(
            x=MONTHS,
            y=by_month["index"],
            mode="lines+markers",
            line={"color": DAY_TYPE_COLORS["Weekday"], "width": 2},
            marker={"size": 8, "color": DAY_TYPE_COLORS["Weekday"], "line": {"color": "#ffffff", "width": 2}},
            customdata=by_month[["vehicles"]].to_numpy(),
            hovertemplate="<b>%{x}</b><br>%{y:.0f}% of a typical month<br>"
            "%{customdata[0]:,.0f} vehicles per day on average<extra></extra>",
        )
    )
    lo, hi = by_month["index"].min(), by_month["index"].max()
    pad = max(4, (hi - lo) * 0.25)
    fig.update_yaxes(
        range=[min(lo, 100) - pad, max(hi, 100) + pad],
        gridcolor=GRID,
        ticksuffix="%",
        title={"text": "Share of a typical month", "font": {"color": TEXT_SECONDARY}},
    )

    busiest, quietest = int(by_month["index"].idxmax()), int(by_month["index"].idxmin())
    locations = rounded["location_key"].nunique()
    where = (
        f"{locations} year-round count locations"
        if street == ALL_STREETS
        else f"{street} ({locations} year-round count location{'s' if locations != 1 else ''})"
    )
    summary = (
        f"Traffic is highest in {MONTH_NAMES[busiest - 1]}, {by_month['index'].max() - 100:+.0f}% compared "
        f"with a typical month, and lowest in {MONTH_NAMES[quietest - 1]}, "
        f"{by_month['index'].min() - 100:+.0f}%, across {where}."
    )
    rows = [
        {"month": MONTH_NAMES[i - 1], "index": round(r["index"], 1), "vehicles": round(r["vehicles"])}
        for i, r in by_month.iterrows()
        if pd.notna(r["index"])
    ]
    return fig, summary, rows


def seasonal_bias_note(m: pd.DataFrame, city: str) -> tuple[None, str, list]:
    """No year-round counts: explain, in words, why there's no monthly pattern and how the
    timing of the counts can bias the rest of the page."""
    # A count that runs past the end of a month goes to the month holding most of its days
    main_month = m.sort_values("days", ascending=False).drop_duplicates(["location_key", "count_year"])
    per_month = main_month["month"].value_counts().reindex(range(1, 13), fill_value=0)
    total = int(per_month.sum())
    if total == 0:
        return None, f"There are no {city} counts for this year.", []
    top = int(per_month.idxmax())
    spring = int(per_month.loc[[3, 4, 5, 6]].sum())
    summer_winter = int(per_month.loc[[7, 8, 12, 1]].sum())
    summary = (
        f"There's no monthly pattern to show for {city}, because almost every location was counted once, "
        f"usually for one or two full days. The counts also bunch up in spring: {per_month[top]} of {total} "
        f"were taken in {MONTH_NAMES[top - 1]} and {spring} in March through June, but only {summer_winter} in "
        "July, August, December and January combined. So the hour-of-day profiles mostly describe spring "
        "weekdays, and summer and holiday-season traffic is barely represented. Comparing two streets can be "
        "off as well if one was counted in May and the other in November. The daily volumes on the map are "
        "less affected: PennDOT converts its counts to an annual average."
    )
    return None, summary, []


def short_label(name: str, limit: int = 26) -> str:
    """Axis label for long multi-street names; the hover keeps the full name."""
    return name if len(name) <= limit else name[: limit - 1].rstrip(" ,") + "…"


def corridor_chart(year: str, street: str, city: str) -> tuple[go.Figure, list]:
    c = corridors[corridors["city"] == city]
    c = c if year == "both" else c[c["count_year"] == int(year)]
    top = (
        c.groupby("street_name", as_index=False)[["miles", "adt_x_miles", "segments"]]
        .sum()
        .query("miles >= 0.25")  # skip tiny fragments so short ramps don't dominate
        .assign(avg_adt=lambda d: d["adt_x_miles"] / d["miles"])
        .nlargest(15, "avg_adt")
        .sort_values("avg_adt")
    )
    # Bars wear the map's color for their volume band, so the two views read alike
    colors = [volume_color(v) for v in top["avg_adt"]]
    opacity = [1.0 if street in (ALL_STREETS, s) else 0.3 for s in top["street_name"]]
    fig = go.Figure(
        go.Bar(
            x=top["avg_adt"],
            y=top["street_name"].map(short_label),
            orientation="h",
            marker={"color": colors, "opacity": opacity, "cornerradius": 4},
            customdata=top[["miles", "segments", "street_name"]],
            hovertemplate=(
                "<b>%{customdata[2]}</b><br>%{x:,.0f} vehicles/day (length-weighted)<br>"
                "%{customdata[0]:.1f} miles, %{customdata[1]} segments<extra></extra>"
            ),
        )
    )
    fig.update_layout(
        template="plotly_white",
        height=CHART_HEIGHT,
        margin={"l": 0, "r": 8, "t": 36, "b": 0},
        font=FONT,
        hoverlabel=HOVER,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        xaxis={"gridcolor": GRID, "tickformat": ",.0f", "title": None},
        yaxis={"title": None},
        bargap=0.3,
        showlegend=False,
    )
    rows = (
        top.sort_values("avg_adt", ascending=False)
        .assign(avg_adt=lambda d: d["avg_adt"].round(0), miles=lambda d: d["miles"].round(2))[
            ["street_name", "avg_adt", "miles", "segments"]
        ]
        .to_dict("records")
    )
    return fig, rows


FONTS = "https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700&display=swap"
app = Dash(__name__, external_stylesheets=[dbc.themes.BOOTSTRAP, FONTS], title="City Traffic Volumes")


def segmented(id_: str, options: list[dict], value: str) -> dbc.RadioItems:
    """A row of toggle buttons for a short list of choices (styled in style.css)."""
    return dbc.RadioItems(
        id=id_,
        options=options,
        value=value,
        className="segmented",
        inputClassName="btn-check",
        labelClassName="segment",
        labelCheckedClassName="is-active",
    )


def section(title: str, *children, description=None, className: str = "") -> html.Section:
    head = [html.H2(title)]
    if description is not None:
        head.append(description)
    return html.Section(
        [html.Div(head, className="section-head"), *children], className=f"section {className}"
    )


app.layout = html.Div(
    [
        html.Header(
            [
                html.H1(id="title"),
                html.P(id="subtitle", className="subtitle"),
            ],
            className="masthead wrap",
        ),
        html.Div(
            html.Div(
                [
                    html.Div(
                        [
                            html.Label("City", className="control-label"),
                            segmented("city", list(CITIES), DEFAULT_CITY),
                        ],
                        className="control",
                    ),
                    html.Div(
                        [
                            html.Label("Street", className="control-label", htmlFor="street"),
                            dcc.Dropdown(
                                STREET_OPTIONS[DEFAULT_CITY], ALL_STREETS, id="street", clearable=False
                            ),
                        ],
                        className="control control-street",
                    ),
                    html.Div(
                        [
                            html.Label("Count year", className="control-label"),
                            segmented(
                                "year", [{"label": v, "value": k} for k, v in YEAR_OPTIONS.items()], "both"
                            ),
                        ],
                        className="control",
                    ),
                    html.Div(
                        dbc.Checklist(
                            options=[{"label": "Show other counts and estimates", "value": "context"}],
                            value=[],
                            id="context",
                            switch=True,
                        ),
                        className="control control-context",
                    ),
                ],
                className="controls wrap",
            ),
            className="control-bar",
        ),
        html.Main(
            [
                html.Div(id="kpis", className="kpis"),
                html.Div(id="volume-key", className="volume-key"),
                dcc.Graph(
                    id="street-map", className="map", config={"displayModeBar": False, "scrollZoom": True}
                ),
                html.P(id="map-note", className="note"),
                html.Div(
                    [
                        section(
                            "Traffic by hour of day",
                            html.Div(
                                [
                                    html.Label("Street", className="control-label", htmlFor="hour-street"),
                                    dcc.Dropdown(
                                        HOURLY_STREETS[DEFAULT_CITY],
                                        ALL_STREETS,
                                        id="hour-street",
                                        clearable=False,
                                    ),
                                ],
                                className="control inline-control",
                            ),
                            html.P(id="hourly-summary", className="summary"),
                            dcc.Graph(id="hourly-chart", config={"displayModeBar": False}),
                            html.Details(
                                [
                                    html.Summary("Table view"),
                                    dash_table.DataTable(
                                        id="hourly-table",
                                        columns=[
                                            {"name": "Hour", "id": "hour"},
                                            {
                                                "name": "Weekday vehicles",
                                                "id": "Weekday",
                                                "type": "numeric",
                                                "format": dash_table.Format.Format(group=","),
                                            },
                                            {
                                                "name": "Weekend vehicles",
                                                "id": "Weekend",
                                                "type": "numeric",
                                                "format": dash_table.Format.Format(group=","),
                                            },
                                        ],
                                        style_cell={
                                            "fontFamily": FONT["family"],
                                            "textAlign": "left",
                                            "padding": "8px 12px",
                                            "border": "none",
                                        },
                                        style_header={
                                            "fontWeight": 600,
                                            "borderBottom": "1px solid var(--rule)",
                                            "background": "transparent",
                                        },
                                        style_data={
                                            "borderBottom": "1px solid var(--rule)",
                                            "background": "transparent",
                                        },
                                    ),
                                ]
                            ),
                            description=html.P(id="hour-note", className="description"),
                        ),
                        section(
                            "Busiest streets",
                            dcc.Graph(id="corridor-chart", config={"displayModeBar": False}),
                            html.Details(
                                [
                                    html.Summary("Table view"),
                                    dash_table.DataTable(
                                        id="corridor-table",
                                        columns=[
                                            {"name": "Street", "id": "street_name"},
                                            {
                                                "name": "Avg daily volume",
                                                "id": "avg_adt",
                                                "type": "numeric",
                                                "format": dash_table.Format.Format(group=","),
                                            },
                                            {"name": "Miles counted", "id": "miles", "type": "numeric"},
                                            {"name": "Segments", "id": "segments", "type": "numeric"},
                                        ],
                                        style_cell={
                                            "fontFamily": FONT["family"],
                                            "textAlign": "left",
                                            "padding": "8px 12px",
                                            "border": "none",
                                        },
                                        style_header={
                                            "fontWeight": 600,
                                            "borderBottom": "1px solid var(--rule)",
                                            "background": "transparent",
                                        },
                                        style_data={
                                            "borderBottom": "1px solid var(--rule)",
                                            "background": "transparent",
                                        },
                                    ),
                                ]
                            ),
                            description=html.P(
                                "Average daily volume per street, weighted by segment length. Streets with at least "
                                "a quarter mile counted.",
                                className="description",
                            ),
                        ),
                    ],
                    className="pair",
                ),
                section(
                    "Traffic by month",
                    html.Div(
                        [
                            html.Label("Street", className="control-label", htmlFor="month-street"),
                            dcc.Dropdown(
                                MONTH_STREETS[DEFAULT_CITY], ALL_STREETS, id="month-street", clearable=False
                            ),
                        ],
                        id="month-street-wrap",
                        className="control inline-control",
                    ),
                    html.P(id="monthly-summary", className="summary"),
                    html.Div(
                        [
                            dcc.Graph(id="monthly-chart", config={"displayModeBar": False}),
                            html.Details(
                                [
                                    html.Summary("Table view"),
                                    dash_table.DataTable(
                                        id="monthly-table",
                                        style_cell={
                                            "fontFamily": FONT["family"],
                                            "textAlign": "left",
                                            "padding": "8px 12px",
                                            "border": "none",
                                        },
                                        style_header={
                                            "fontWeight": 600,
                                            "borderBottom": "1px solid var(--rule)",
                                            "background": "transparent",
                                        },
                                        style_data={
                                            "borderBottom": "1px solid var(--rule)",
                                            "background": "transparent",
                                        },
                                    ),
                                ]
                            ),
                        ],
                        id="monthly-body",
                    ),
                    description=html.P(id="month-note", className="description"),
                    className="section-month",
                ),
                section(
                    "Counted segments",
                    dash_table.DataTable(
                        id="segment-table",
                        page_size=15,
                        sort_action="native",
                        filter_action="native",
                        columns=[
                            {"name": "Street", "id": "street_name"},
                            {
                                "name": "Daily volume",
                                "id": "adt",
                                "type": "numeric",
                                "format": dash_table.Format.Format(group=","),
                            },
                            {
                                "name": "Weekday volume",
                                "id": "awdt",
                                "type": "numeric",
                                "format": dash_table.Format.Format(group=","),
                            },
                            {
                                "name": "Busiest AM hour (vehicles)",
                                "id": "am_peak_volume",
                                "type": "numeric",
                                "format": dash_table.Format.Format(group=","),
                            },
                            {
                                "name": "Busiest PM hour (vehicles)",
                                "id": "pm_peak_volume",
                                "type": "numeric",
                                "format": dash_table.Format.Format(group=","),
                            },
                            {"name": "Count date", "id": "count_date"},
                            {"name": "Miles", "id": "length_mi", "type": "numeric"},
                        ],
                        style_cell={
                            "fontFamily": FONT["family"],
                            "textAlign": "left",
                            "padding": "8px 12px",
                            "border": "none",
                        },
                        style_header={
                            "fontWeight": 600,
                            "borderBottom": "1px solid var(--rule)",
                            "background": "transparent",
                        },
                        style_data={"borderBottom": "1px solid var(--rule)", "background": "transparent"},
                    ),
                    description=html.P(
                        "Sort or filter any column. Filter text such as >20000 works on numbers.",
                        className="description",
                    ),
                ),
            ],
            className="wrap",
        ),
        html.Footer(
            "Built with Spark SQL over Parquet and Plotly Dash. Counts from 2023–2024.",
            className="footer wrap",
        ),
    ]
)


@app.callback(
    Output("title", "children"),
    Output("subtitle", "children"),
    Output("map-note", "children"),
    Output("hour-note", "children"),
    Output("street", "options"),
    Output("street", "value"),
    Input("city", "value"),
)
def switch_city(city: str):
    c = CITIES[city]
    links = []
    for i, (label, href) in enumerate(c["sources"]):
        links += ([" and "] if i else []) + [html.A(label, href=href)]
    hour_note = c["hour_note"] + " Pick a street to see its own pattern; it follows the street chosen above."
    return (
        c["title"],
        [c["subtitle"], *links, "."],
        c["map_note"],
        hour_note,
        STREET_OPTIONS[city],
        ALL_STREETS,
    )


@app.callback(
    Output("kpis", "children"),
    Output("volume-key", "children"),
    Output("street-map", "figure"),
    Output("corridor-chart", "figure"),
    Output("corridor-table", "data"),
    Output("segment-table", "data"),
    Input("city", "value"),
    Input("street", "value"),
    Input("year", "value"),
    Input("context", "value"),
)
def update(city: str, street: str, year: str, context: list[str]):
    in_city = segments[segments["city"] == city]
    if street not in STREET_OPTIONS[city]:  # mid-switch: the old city's street
        street = ALL_STREETS
    shown = year_filter(in_city[in_city["is_recent_count"]], year)
    ctx = in_city[~in_city["is_recent_count"]] if "context" in context else None

    focus = shown if street == ALL_STREETS else shown[shown["street_name"] == street]
    busiest = focus.loc[focus["adt"].idxmax()] if not focus.empty else None
    scope = "citywide" if street == ALL_STREETS else street
    kpis = [
        kpi(
            "Segments counted",
            f"{len(focus):,}",
            f"{focus['length_mi'].sum():,.1f} miles of {CITIES[city]['network']}, {scope}",
        ),
        kpi(
            "Median daily volume",
            fmt_int(focus["adt"].median()) if not focus.empty else "–",
            "vehicles per segment per day",
        ),
        kpi(
            "Busiest segment",
            fmt_int(busiest["adt"]) if busiest is not None else "–",
            f"{busiest['street_name']}, counted {pd.to_datetime(busiest['count_date']):%b %Y}"
            if busiest is not None
            else "",
        ),
    ]

    fig_map = street_map(shown, ctx, street, city)
    fig_corridors, corridor_rows = corridor_chart(year, street, city)
    table = (
        focus.sort_values("adt", ascending=False)
        .assign(count_date=lambda d: pd.to_datetime(d["count_date"]).dt.strftime("%Y-%m-%d"))[
            ["street_name", "adt", "awdt", "am_peak_volume", "pm_peak_volume", "count_date", "length_mi"]
        ]
        .to_dict("records")
    )
    return kpis, volume_key(city, ctx is not None), fig_map, fig_corridors, corridor_rows, table


def hourly_street_for(street: str, city: str) -> str:
    """The hour chart follows the map's street when it has hourly counts. Map names
    can carry a travel direction ('Roosevelt Blvd NB'); hourly counts combine both."""
    options = HOURLY_STREETS[city]
    for name in (street, re.sub(r" (NB|SB|EB|WB)$", "", street)):
        if name in options:
            return name
    return ALL_STREETS


@app.callback(
    Output("hour-street", "options"),
    Output("hour-street", "value"),
    Input("city", "value"),
    Input("street", "value"),
)
def follow_map_street(city: str, street: str):
    return HOURLY_STREETS[city], hourly_street_for(street, city)


@app.callback(
    Output("hourly-chart", "figure"),
    Output("hourly-summary", "children"),
    Output("hourly-table", "data"),
    Input("hour-street", "value"),
    Input("year", "value"),
    Input("city", "value"),
)
def update_hourly(street: str, year: str, city: str):
    if street not in HOURLY_STREETS[city]:
        street = ALL_STREETS
    return hourly_chart(street, year, city)


MONTH_NOTES = {
    "Seattle": "How each month's traffic compares with a typical month, at the SDOT locations "
    "counted for a week every month (about 20 arterials and bridges). Each location is compared with its own average, so "
    "busy and quiet streets weigh the same. Pick one of those streets to see its pattern.",
    "Philadelphia": "A seasonal pattern needs the same places counted across the year. Philadelphia's "
    "counts don't allow that.",
}
TABLE_COLUMNS = [
    {"name": "Month", "id": "month"},
    {"name": "Share of a typical month (%)", "id": "index", "type": "numeric"},
    {
        "name": "Avg vehicles per day",
        "id": "vehicles",
        "type": "numeric",
        "format": dash_table.Format.Format(group=","),
    },
]


@app.callback(
    Output("month-street", "options"),
    Output("month-street", "value"),
    Output("month-street-wrap", "style"),
    Output("month-note", "children"),
    Input("city", "value"),
    Input("street", "value"),
)
def follow_map_street_monthly(city: str, street: str):
    options = MONTH_STREETS.get(city, [ALL_STREETS])
    value = next((n for n in (street, re.sub(r" (NB|SB|EB|WB)$", "", street)) if n in options), ALL_STREETS)
    hidden = {"display": "none"} if len(options) == 1 else {}
    return options, value, hidden, MONTH_NOTES[city]


@app.callback(
    Output("monthly-chart", "figure"),
    Output("monthly-summary", "children"),
    Output("monthly-table", "data"),
    Output("monthly-table", "columns"),
    Output("monthly-body", "style"),
    Input("month-street", "value"),
    Input("year", "value"),
    Input("city", "value"),
)
def update_monthly(street: str, year: str, city: str):
    if street not in MONTH_STREETS.get(city, [ALL_STREETS]):
        street = ALL_STREETS
    fig, summary, rows = monthly_chart(street, year, city)
    if fig is None:  # no year-round counts: the summary explains why
        return go.Figure(), summary, [], TABLE_COLUMNS, {"display": "none"}
    return fig, summary, rows, TABLE_COLUMNS, {}


if __name__ == "__main__":
    # HOST=0.0.0.0 in Docker so the dashboard is reachable from the host
    app.run(host=os.environ.get("HOST", "127.0.0.1"), debug=True)
