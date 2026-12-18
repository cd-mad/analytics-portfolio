"""Philadelphia crashes and red light cameras, 2006-2025.

Reads the marts that `docker compose run --rm dbt build` exports to data/marts/.
Run with:  uv run python app/app.py   ->  http://127.0.0.1:8050
"""

import math
import os

import dash_bootstrap_components as dbc
import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, State, dash_table, dcc, html, no_update

from crash_camera_app.config import MARTS_DIR

# Matches app/assets/style.css (--ink, --muted, --rule)
TEXT_PRIMARY, TEXT_SECONDARY, GRID = "#1d232b", "#5f6b7a", "#e3e7ec"
FONT = {"color": TEXT_PRIMARY, "family": "'Public Sans', system-ui, sans-serif", "size": 13}
HOVER = {"bgcolor": "#ffffff", "bordercolor": GRID, "font": {"color": TEXT_PRIMARY, "family": FONT["family"]}}
# Categorical slots 1 and 2 of the portfolio palette, plus the context gray
BLUE, ORANGE, CONTEXT_GRAY = "#257de0", "#f47230", "#b4b4b4"
PERIOD_COLORS = {"before": CONTEXT_GRAY, "start year": ORANGE, "after": BLUE}
PERIOD_LABELS = {
    "before": "Before tickets",
    "start year": "Year tickets began",
    "after": "After tickets began",
}
GROUP_COLORS = {"camera intersections": BLUE, "other signalized intersections": CONTEXT_GRAY}
GROUP_LABELS = {
    "camera intersections": "Camera sites",
    "other signalized intersections": "Other traffic signals",
}
ALL_SITES = "All camera sites"
RADIUS_M = 100  # dbt var camera_radius_m
CITY_VIEW = {"lat": 40.003, "lon": -75.115, "zoom": 10.2}
SITE_ZOOM = 15.4
MAP_HEIGHT, CHART_HEIGHT = 600, 400
ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/{}/MapServer/tile/{{z}}/{{y}}/{{x}}"
# Esri's gray canvas stops at tile level 16 and its street map at 19; past those they serve
# "Map data not yet available" images. Each source says where it stops, so the map enlarges
# its last tiles instead. Zoomed in past the gray canvas, the street map takes over, turned gray.
# (The map asks for tiles one level finer than its zoom, so tile level 16 is map zoom 15.)
CLOSE_ZOOM = 15.5
BASEMAP_STYLE = {
    "version": 8,
    "sources": {
        "gray": {
            "type": "raster",
            "tiles": [ESRI.format("Canvas/World_Light_Gray_Base")],
            "tileSize": 256,
            "maxzoom": 16,
            "attribution": "Esri",
        },
        "streets": {
            "type": "raster",
            "tiles": [ESRI.format("World_Street_Map")],
            "tileSize": 256,
            "maxzoom": 19,
            "attribution": "Esri",
        },
    },
    "layers": [
        {"id": "background", "type": "background", "paint": {"background-color": "#ffffff"}},
        {"id": "gray", "type": "raster", "source": "gray", "maxzoom": CLOSE_ZOOM},
        {
            "id": "streets",
            "type": "raster",
            "source": "streets",
            "minzoom": CLOSE_ZOOM,
            "paint": {"raster-saturation": -1, "raster-contrast": -0.35, "raster-brightness-min": 0.25},
        },
    ],
}
SOURCES = {
    "cameras": "https://opendataphilly.org/datasets/red-light-cameras/",
    "crashes": "https://gis.penndot.pa.gov/gishub/crashZip/Crash_Data_Dictionary_2026.pdf",
}

sites = pd.read_parquet(MARTS_DIR / "dim_camera_intersection").sort_values("intersection")
yearly = pd.read_parquet(MARTS_DIR / "mart_camera_crashes_yearly")
groups = pd.read_parquet(MARTS_DIR / "mart_crashes_yearly_by_group")
points = pd.read_parquet(MARTS_DIR / "mart_camera_crash_points")
quality = pd.read_parquet(MARTS_DIR / "mart_data_quality").sort_values("crash_year")
FIRST_YEAR, LAST_YEAR = int(quality["crash_year"].min()), int(quality["crash_year"].max())
YEARS = f"{FIRST_YEAR}–{LAST_YEAR}"
SITE_BY_NAME = sites.set_index("intersection")


def fmt_int(v) -> str:
    return f"{int(v):,}"


def fmt_date(d) -> str:
    d = pd.Timestamp(d)
    return f"{d:%B} {d.day}, {d.year}"


def base_layout(fig: go.Figure, height: int = CHART_HEIGHT) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin={"l": 8, "r": 8, "t": 16, "b": 8},
        font=FONT,
        hoverlabel=HOVER,
        showlegend=False,
        bargap=0.25,
    )
    fig.update_xaxes(showgrid=False, linecolor=GRID, ticks="", dtick=2, tickformat="d")
    fig.update_yaxes(gridcolor=GRID, zeroline=False, rangemode="tozero", tickformat=",")
    return fig


# --- Map --------------------------------------------------------------------


def circle(lat: float, lon: float, radius_m: float = RADIUS_M, steps: int = 64) -> tuple[list, list]:
    """Points around a circle of radius_m meters, for drawing the camera radius."""
    dlat = radius_m / 111_195
    dlon = dlat / math.cos(math.radians(lat))
    angles = [2 * math.pi * i / steps for i in range(steps + 1)]
    return [lat + dlat * math.sin(a) for a in angles], [lon + dlon * math.cos(a) for a in angles]


def site_hover(r: pd.Series) -> str:
    return (
        f"<b>{r['intersection']}</b><br>"
        f"{r['camera_count']} camera{'s' if r['camera_count'] != 1 else ''}, tickets since {fmt_date(r['first_ticket_date'])}<br>"
        f"{fmt_int(r['total_crashes'])} crashes within {RADIUS_M} m, {YEARS}"
    )


def crash_map(site: str) -> go.Figure:
    fig = go.Figure()
    focus = site != ALL_SITES
    if focus:
        s = SITE_BY_NAME.loc[site]
        lats, lons = circle(s["latitude"], s["longitude"])
        fig.add_trace(
            go.Scattermap(
                lat=lats, lon=lons, mode="lines", line={"color": TEXT_SECONDARY, "width": 1}, hoverinfo="skip"
            )
        )
        crashes = points[points["intersection"] == site]
        for period, color in PERIOD_COLORS.items():
            p = crashes[crashes["period"] == period]
            if p.empty:
                continue
            fig.add_trace(
                go.Scattermap(
                    lat=p["latitude"],
                    lon=p["longitude"],
                    mode="markers",
                    marker={"size": 9, "color": color, "opacity": 0.85},
                    hovertext=[
                        f"Crash in {y}: {PERIOD_LABELS[period].lower()}"
                        + (" · red light running" if rl else "")
                        + (" · serious or fatal injury" if sf else "")
                        for y, rl, sf in zip(
                            p["crash_year"],
                            p["is_running_red_light"],
                            p["is_fatal_or_serious_injury"],
                            strict=True,
                        )
                    ],
                    hovertemplate="%{hovertext}<extra></extra>",
                )
            )
        view = {"lat": s["latitude"], "lon": s["longitude"], "zoom": SITE_ZOOM}
    else:
        view = CITY_VIEW

    # Camera sites: size grows with crashes nearby (square root, so area tracks the count)
    sizes = 8 + 22 * (sites["total_crashes"] / sites["total_crashes"].max()) ** 0.5
    fig.add_trace(
        go.Scattermap(
            lat=sites["latitude"],
            lon=sites["longitude"],
            mode="markers",
            marker={
                "size": 14 if focus else sizes,
                "color": BLUE
                if not focus
                else [TEXT_PRIMARY if n == site else CONTEXT_GRAY for n in sites["intersection"]],
                "opacity": 0.9 if not focus else 0.6,
            },
            customdata=sites["intersection"],
            hovertext=sites.apply(site_hover, axis=1),
            hovertemplate="%{hovertext}<extra></extra>",
        )
    )
    fig.update_layout(
        map={
            "style": BASEMAP_STYLE,
            "center": {"lat": view["lat"], "lon": view["lon"]},
            "zoom": view["zoom"],
        },
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        height=MAP_HEIGHT,
        font=FONT,
        hoverlabel=HOVER,
        showlegend=False,
        uirevision=site,  # keep the user's pan/zoom until the site changes
    )
    return fig


def map_key(site: str) -> list:
    if site == ALL_SITES:
        items = [
            html.Span(
                [
                    html.Span(className="dot", style={"background": BLUE}),
                    "Camera site, sized by crashes nearby",
                ],
                className="key-item",
            )
        ]
        return [html.Span("Click a site to see its crashes", className="key-title"), *items]
    items = [
        html.Span(
            [html.Span(className="dot", style={"background": color}), PERIOD_LABELS[p]], className="key-item"
        )
        for p, color in PERIOD_COLORS.items()
    ]
    items.append(
        html.Span(
            [html.Span(className="ring"), f"{RADIUS_M} m around the site"], className="key-item key-context"
        )
    )
    return [html.Span("Crashes", className="key-title"), *items]


# --- Crashes per year at one site, or all sites ------------------------------


def year_position(d) -> float:
    """A date as a position on the year axis, where year Y's bar spans Y-0.5 to Y+0.5."""
    d = pd.Timestamp(d)
    days = 366 if d.is_leap_year else 365
    return d.year - 0.5 + (d.dayofyear - 1) / days


def per_year(values: pd.Series) -> str:
    return f"{values.mean():.1f}" if len(values) else "–"


def site_chart(site: str) -> tuple[go.Figure, list, list]:
    fig = go.Figure()
    if site == ALL_SITES:
        y = yearly.groupby("crash_year", as_index=False)[["crashes", "red_light_running_crashes"]].sum()
        fig.add_trace(
            go.Bar(
                x=y["crash_year"],
                y=y["crashes"],
                marker={"color": BLUE, "cornerradius": 4},
                customdata=y["red_light_running_crashes"],
                hovertemplate="%{x}: %{y:,} crashes (%{customdata:,} red light running)<extra></extra>",
            )
        )
        summary = [
            f"Crashes within {RADIUS_M} m of the {len(sites)} camera sites, all sites together. Tickets began "
            f"in different years ({sites['ticket_start_year'].min()}–{sites['ticket_start_year'].max()}), so "
            "pick a site to compare its years before and after."
        ]
        rows = y.assign(period="").to_dict("records")
        return base_layout(fig), summary, rows

    s = SITE_BY_NAME.loc[site]
    y = yearly[yearly["intersection"] == site].sort_values("crash_year")
    fig.add_trace(
        go.Bar(
            x=y["crash_year"],
            y=y["crashes"],
            marker={"color": [PERIOD_COLORS[p] for p in y["period"]], "cornerradius": 4},
            customdata=list(
                zip(
                    [PERIOD_LABELS[p].lower() for p in y["period"]],
                    y["red_light_running_crashes"],
                    strict=True,
                )
            ),
            hovertemplate="%{x}: %{y:,} crashes, %{customdata[0]} (%{customdata[1]} red light running)<extra></extra>",
        )
    )
    start = year_position(s["first_ticket_date"])
    if start > FIRST_YEAR - 0.5:
        fig.add_vline(x=start, line={"color": TEXT_PRIMARY, "width": 1.5, "dash": "dash"})
        fig.add_annotation(
            x=start,
            y=1,
            yref="paper",
            text=f"Tickets began {pd.Timestamp(s['first_ticket_date']).strftime('%b %Y')}",
            showarrow=False,
            xanchor="left",
            xshift=6,
            yanchor="top",
            font={"color": TEXT_PRIMARY, "size": 12},
            bgcolor="rgba(255,255,255,0.85)",
        )
    base_layout(fig)

    before = y[y["period"] == "before"]
    after = y[y["period"] == "after"]
    if before.empty:
        summary = [
            html.B("No years before this camera in the crash data. "),
            f"Tickets began {fmt_date(s['first_ticket_date'])}; the crash data starts in {FIRST_YEAR}. "
            f"Since then: {per_year(after['crashes'])} crashes a year within {RADIUS_M} m.",
        ]
    else:
        b_years, a_years = before["crash_year"], after["crash_year"]
        other = groups[groups["site_group"] == "other signalized intersections"].set_index("crash_year")[
            "crashes"
        ]
        change = other.loc[a_years].mean() / other.loc[b_years].mean() - 1
        site_change = (
            after["crashes"].mean() / before["crashes"].mean() - 1 if before["crashes"].sum() else None
        )
        summary = [
            f"Before tickets ({span(b_years)}): ",
            html.B(f"{per_year(before['crashes'])} crashes a year"),
            f" within {RADIUS_M} m. After ({span(a_years)}): ",
            html.B(f"{per_year(after['crashes'])} a year"),
            f" ({direction(site_change)})" if site_change is not None else "",
            f". The year tickets began ({int(s['ticket_start_year'])}) is left out of both. "
            f"Over the same years, crashes at other traffic signals across the city went "
            f"{direction(change)}, so part of any change is citywide.",
        ]
        if len(before) <= 2:
            summary.append(
                f" With only {len(before)} year{'s' if len(before) > 1 else ''} before, the before figure is thin."
            )
        if FIRST_YEAR in set(b_years):
            share = quality.set_index("crash_year").loc[FIRST_YEAR, "share_without_coordinates"]
            summary.append(
                f" In {FIRST_YEAR}, {share:.0%} of the city's crashes have no location and can't be counted "
                "for any site, so the before figure runs low."
            )
    rows = y[["crash_year", "period", "crashes", "red_light_running_crashes"]].assign(
        period=y["period"].map(PERIOD_LABELS)
    )
    return fig, summary, rows.to_dict("records")


def direction(change: float) -> str:
    """-0.14 -> 'down 14%', 0.09 -> 'up 9%'."""
    return f"{'down' if change < 0 else 'up'} {abs(change):.0%}"


def span(years: pd.Series) -> str:
    lo, hi = int(years.min()), int(years.max())
    return str(lo) if lo == hi else f"{lo}–{hi}"


# --- Camera sites vs other signals (static) ----------------------------------


def end_label(fig: go.Figure, x, y, text: str) -> None:
    """Name a line at its last point (text in ink; the line beside it carries the color)."""
    fig.add_annotation(
        x=x,
        y=y,
        text=text,
        showarrow=False,
        xanchor="left",
        xshift=8,
        font={"color": TEXT_PRIMARY, "size": 12},
    )


def trend_chart() -> go.Figure:
    fig = go.Figure()
    for group, color in GROUP_COLORS.items():
        g = groups[groups["site_group"] == group].sort_values("crash_year")
        fig.add_trace(
            go.Scatter(
                x=g["crash_year"],
                y=g["crashes_index"],
                mode="lines+markers",
                line={"color": color, "width": 2},
                marker={"size": 8, "color": color, "line": {"color": "#ffffff", "width": 2}},
                name=GROUP_LABELS[group],
                customdata=g["crashes"],
                hovertemplate=f"{GROUP_LABELS[group]}, %{{x}}: %{{customdata:,}} crashes (index %{{y:.0f}})<extra></extra>",
            )
        )
        last = g.iloc[-1]
        end_label(fig, last["crash_year"], last["crashes_index"], GROUP_LABELS[group])
    fig.add_hline(y=100, line={"color": GRID, "width": 1})
    base_layout(fig)
    fig.update_layout(margin={"l": 8, "r": 150, "t": 16, "b": 8}, hovermode="x unified")
    fig.update_xaxes(range=[FIRST_YEAR - 0.5, LAST_YEAR + 0.5])
    fig.update_yaxes(
        rangemode="normal", title={"text": "100 = the group's yearly average", "font": {"size": 12}}
    )
    return fig


def red_light_chart() -> go.Figure:
    fig = go.Figure()
    for group, color in GROUP_COLORS.items():
        g = groups[groups["site_group"] == group].sort_values("crash_year")
        share = g["red_light_running_crashes"] / g["crashes"]
        fig.add_trace(
            go.Scatter(
                x=g["crash_year"],
                y=share,
                mode="lines+markers",
                line={"color": color, "width": 2},
                marker={"size": 8, "color": color, "line": {"color": "#ffffff", "width": 2}},
                name=GROUP_LABELS[group],
                customdata=list(zip(g["red_light_running_crashes"], g["crashes"], strict=True)),
                hovertemplate=(
                    f"{GROUP_LABELS[group]}, %{{x}}: %{{y:.1%}} "
                    "(%{customdata[0]:,} of %{customdata[1]:,} crashes)<extra></extra>"
                ),
            )
        )
        end_label(fig, g["crash_year"].iloc[-1], share.iloc[-1], GROUP_LABELS[group])
    base_layout(fig)
    fig.update_layout(margin={"l": 8, "r": 150, "t": 16, "b": 8}, hovermode="x unified")
    fig.update_xaxes(range=[FIRST_YEAR - 0.5, LAST_YEAR + 0.5])
    fig.update_yaxes(tickformat=".0%")
    return fig


def group_rows() -> list[dict]:
    wide = groups.pivot(
        index="crash_year", columns="site_group", values=["crashes", "red_light_running_crashes"]
    )
    out = pd.DataFrame(
        {
            "crash_year": wide.index,
            "camera_crashes": wide[("crashes", "camera intersections")].values,
            "camera_red_light": wide[("red_light_running_crashes", "camera intersections")].values,
            "other_crashes": wide[("crashes", "other signalized intersections")].values,
            "other_red_light": wide[("red_light_running_crashes", "other signalized intersections")].values,
        }
    )
    return out.to_dict("records")


# --- Page ---------------------------------------------------------------------

FONTS = "https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700&display=swap"
app = Dash(
    __name__,
    external_stylesheets=[dbc.themes.BOOTSTRAP, FONTS],
    title="Philadelphia Crashes and Red Light Cameras",
)

TABLE_STYLE = {
    "style_cell": {
        "fontFamily": FONT["family"],
        "textAlign": "left",
        "padding": "8px 12px",
        "border": "none",
    },
    "style_header": {"fontWeight": 600, "borderBottom": "1px solid var(--rule)", "background": "transparent"},
    "style_data": {"borderBottom": "1px solid var(--rule)", "background": "transparent"},
}
NUM = {"type": "numeric", "format": dash_table.Format.Format(group=",")}


def table(id_: str, columns: list[tuple[str, str, bool]], data=None) -> html.Details:
    return html.Details(
        [
            html.Summary("Table view"),
            dash_table.DataTable(
                id=id_,
                data=data,
                columns=[
                    {"name": name, "id": col, **(NUM if numeric else {})} for name, col, numeric in columns
                ],
                **TABLE_STYLE,
            ),
        ]
    )


def kpi(label: str, value: str, note: str = "") -> html.Div:
    return html.Div(
        [
            html.Div(label, className="kpi-label"),
            html.Div(value, className="kpi-value"),
            html.Div(note, className="kpi-note"),
        ],
        className="kpi",
    )


def section(title: str, *children, description=None) -> html.Section:
    head = [html.H2(title)]
    if description is not None:
        head.append(html.P(description, className="description"))
    return html.Section([html.Div(head, className="section-head"), *children], className="section")


camera_total = int(sites["total_crashes"].sum())
high_missing = quality[quality["share_without_coordinates"] > 0.05]
missing_note = ", ".join(
    f"{int(r.crash_year)} ({r.share_without_coordinates:.0%} of {fmt_int(r.crashes)})"
    for r in high_missing.itertuples()
)

app.layout = html.Div(
    [
        html.Header(
            [
                html.H1(f"Philadelphia crashes and red light cameras, {YEARS}"),
                html.P(
                    [
                        "Crashes reported to PennDOT within ",
                        f"{RADIUS_M} m of each of the city's red light camera sites, before and after tickets began, "
                        "next to crashes at the city's other traffic signals. Data: ",
                        html.A(
                            "Philadelphia Parking Authority cameras", href=SOURCES["cameras"], target="_blank"
                        ),
                        " and ",
                        html.A("PennDOT crash records", href=SOURCES["crashes"], target="_blank"),
                        ".",
                    ],
                    className="subtitle",
                ),
            ],
            className="masthead wrap",
        ),
        html.Div(
            html.Div(
                html.Div(
                    [
                        html.Label("Camera site", className="control-label", htmlFor="site"),
                        dcc.Dropdown(
                            [ALL_SITES, *sites["intersection"]], ALL_SITES, id="site", clearable=False
                        ),
                    ],
                    className="control control-street",
                ),
                className="controls wrap",
            ),
            className="control-bar",
        ),
        html.Main(
            [
                html.Div(
                    [
                        kpi("Camera sites", f"{len(sites)}", f"{int(sites['camera_count'].sum())} cameras"),
                        kpi(
                            "Tickets began",
                            f"{sites['ticket_start_year'].min()}–{sites['ticket_start_year'].max()}",
                            "camera list ends in 2012",
                        ),
                        kpi(
                            f"Crashes within {RADIUS_M} m",
                            fmt_int(camera_total),
                            f"of a camera site, {YEARS}",
                        ),
                        kpi(
                            "Crashes in the city",
                            fmt_int(quality["crashes"].sum()),
                            f"reported to PennDOT, {YEARS}",
                        ),
                    ],
                    className="kpis",
                ),
                html.Div(id="map-key", className="volume-key"),
                dcc.Graph(
                    id="crash-map", className="map", config={"displayModeBar": False, "scrollZoom": True}
                ),
                html.P(
                    f"Each crash within {RADIUS_M} m of a camera site counts for the nearest site. Basemap © Esri.",
                    className="note",
                ),
                section(
                    "Crashes per year",
                    html.P(id="site-summary", className="summary"),
                    dcc.Graph(id="site-chart", config={"displayModeBar": False}),
                    table(
                        "site-table",
                        [
                            ("Year", "crash_year", False),
                            ("Period", "period", False),
                            ("Crashes", "crashes", True),
                            ("Red light running", "red_light_running_crashes", True),
                        ],
                    ),
                    description=html.Span(id="site-description"),
                ),
                section(
                    "Camera sites vs. the city's other traffic signals",
                    dcc.Graph(figure=trend_chart(), config={"displayModeBar": False}),
                    table(
                        "trend-table",
                        [
                            ("Year", "crash_year", False),
                            ("Crashes at camera sites", "camera_crashes", True),
                            ("Crashes at other signals", "other_crashes", True),
                        ],
                        group_rows(),
                    ),
                    description=(
                        "Crashes at traffic signals each year, as an index: 100 is the group's average year. "
                        "Both lines count only crashes PennDOT coded at a traffic signal. Crashes fell across the "
                        "city after 2021, so compare the lines' shapes, not their drop alone."
                    ),
                ),
                section(
                    "Red light running",
                    dcc.Graph(figure=red_light_chart(), config={"displayModeBar": False}),
                    table(
                        "red-light-table",
                        [
                            ("Year", "crash_year", False),
                            ("Red light running at camera sites", "camera_red_light", True),
                            ("Crashes at camera sites", "camera_crashes", True),
                            ("Red light running at other signals", "other_red_light", True),
                            ("Crashes at other signals", "other_crashes", True),
                        ],
                        group_rows(),
                    ),
                    description=(
                        "Share of crashes at traffic signals that PennDOT flagged as red light running. "
                        "Camera sites have only about 10–30 red light running crashes a year (out of 80–240 "
                        "crashes at their signals), so one year can swing by several points."
                    ),
                ),
                section(
                    "About the data",
                    html.Ul(
                        [
                            html.Li(
                                "This shows what happened near the cameras, not what caused it. Sites were picked "
                                "because they had many crashes, and crashes at busy places tend to drift back toward "
                                "normal on their own."
                            ),
                            html.Li(
                                "The camera list comes from the City's open data and ends with cameras that began "
                                "ticketing in December 2012; newer cameras aren't in it. Three sites began in 2005, "
                                f"before the crash data starts in {FIRST_YEAR}, so they have no before years."
                            ),
                            html.Li(
                                'The camera list names 27 intersections, but three "35th/36th/37th Street @ Grays '
                                'Ferry Ave" entries are approaches at 34th St and "59th St @ Walnut St" is an '
                                "approach at 58th St, so there are 23 sites. City Hall's "
                                "point is the building's center, since its cameras watch both sides of it."
                            ),
                            html.Li(
                                "Crashes without coordinates can't be matched to a site: "
                                + (missing_note or "under 5% in every year")
                                + "; under 2% a year from 2008 on. Crashes reported per year fell from about 11,000 to "
                                "about 7,000–9,000 after 2021."
                            ),
                            html.Li(
                                f"A crash counts for a site when PennDOT's point for it is within {RADIUS_M} m of the "
                                "site's center, at the nearest site if two are close. Interstate crashes are left "
                                "out of both the sites and the other signals: I-676 runs under Broad & Vine, and "
                                "its crashes have nothing to do with the signal above."
                            ),
                        ],
                        className="note-list",
                    ),
                ),
                html.Footer(
                    "Built with dbt on Spark and Plotly Dash. Part of an analytics engineering portfolio.",
                    className="footer",
                ),
            ],
            className="wrap",
        ),
    ]
)


@app.callback(
    Output("crash-map", "figure"),
    Output("map-key", "children"),
    Output("site-chart", "figure"),
    Output("site-summary", "children"),
    Output("site-table", "data"),
    Output("site-description", "children"),
    Input("site", "value"),
)
def update(site: str):
    fig, summary, rows = site_chart(site)
    description = (
        f"Crashes within {RADIUS_M} m of {site} each year, colored by whether tickets had begun."
        if site != ALL_SITES
        else ""
    )
    return crash_map(site), map_key(site), fig, summary, rows, description


@app.callback(
    Output("site", "value"),
    Input("crash-map", "clickData"),
    State("site", "value"),
    prevent_initial_call=True,  # otherwise its no_update on page load holds back update()
)
def pick_site(click: dict | None, current: str):
    """Clicking a camera site on the map selects it."""
    if not click:
        return no_update
    name = click["points"][0].get("customdata")
    return name if name and name != current else no_update


if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=8050, debug=False)
