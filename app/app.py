"""Georgia traffic volume dashboard (FHWA TMAS hourly counts).

Reads marts built by scripts/build_marts.py.
Run with:  uv run python app/app.py   ->  http://127.0.0.1:8050
"""

import dash_bootstrap_components as dbc
import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, dash_table, dcc, html

from analytics_portfolio.config import MARTS_DIR, SEEDS_DIR

# Validated categorical slots 1-2 (light mode). Color follows the series, never its rank.
WEEKDAY_COLOR, WEEKEND_COLOR = "#257de0", "#f47230"
BAR_COLOR = "#257de0"
TEXT_PRIMARY, TEXT_SECONDARY, GRID = "#191919", "#666666", "#e6e6e6"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
KEYS = ["state_cd", "station_id"]
ALL_STATE = "All Georgia"
STATE_VIEW = {"lat": 32.7, "lon": -83.4, "zoom": 5.5}

hourly = pd.read_parquet(MARTS_DIR / "mart_hourly_profile.parquet")
monthly = pd.read_parquet(MARTS_DIR / "mart_monthly_volume.parquet")
# One row per station: attributes + location (dim_station) and quality metrics (coverage)
stations = pd.read_parquet(MARTS_DIR / "dim_station.parquet").merge(
    pd.read_parquet(MARTS_DIR / "mart_station_coverage.parquet").drop(columns="year"), on=KEYS
)
cities = pd.read_csv(SEEDS_DIR / "cities.csv", dtype={"state_cd": str}).set_index("city")

# City dropdown: cities that have at least one station, busiest first
_city_counts = stations["city"].value_counts()
CITY_OPTIONS = [{"label": ALL_STATE, "value": ALL_STATE}] + [
    {"label": f"{c} ({n} stations)", "value": c} for c, n in _city_counts.items()
]
# Fixed size scale so a dot means the same volume whatever the filters
MAX_VOLUME = stations["avg_daily_volume"].max()

ROAD_TYPES = (
    stations[["fsystem_cd", "road_type"]].drop_duplicates().sort_values("fsystem_cd")["road_type"].tolist()
)
AREA_TYPES = sorted(stations["area_type"].dropna().unique())
YEAR = int(monthly["year"].max())
_months = sorted(monthly["month"].unique())
PERIOD = (
    f"{YEAR}"
    if len(_months) == 12
    else f"{MONTHS[_months[0] - 1]}–{MONTHS[_months[-1] - 1]} {YEAR}"
    if len(_months) > 1
    else f"{MONTHS[_months[0] - 1]} {YEAR}"
)


def base_layout(fig: go.Figure, height: int = 340) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin={"l": 10, "r": 10, "t": 30, "b": 10},
        font={"color": TEXT_PRIMARY, "family": "system-ui, sans-serif"},
        yaxis={"gridcolor": GRID, "rangemode": "tozero", "tickformat": ",.0f"},
        xaxis={"showgrid": False},
    )
    return fig


def kpi(label: str, value: str, note: str = "") -> dbc.Col:
    return dbc.Col(
        [
            html.Div(label, style={"color": TEXT_SECONDARY, "fontSize": "0.9rem"}),
            html.Div(value, style={"fontSize": "1.9rem", "fontWeight": 600}),
            html.Div(note, style={"color": TEXT_SECONDARY, "fontSize": "0.8rem"}),
        ],
        md=4,
    )


def filter_stations(road: str, area: str, city: str) -> pd.DataFrame:
    s = stations
    if road != "All":
        s = s[s["road_type"] == road]
    if area != "All":
        s = s[s["area_type"] == area]
    if city != ALL_STATE:
        s = s[s["city"] == city]
    return s


def station_map(s: pd.DataFrame, city: str) -> go.Figure:
    located = s[s["has_location"]].copy()
    vol = located["avg_daily_volume"].fillna(0)
    located["size"] = 6 + 22 * (vol / MAX_VOLUME) ** 0.5  # area grows with volume
    located["city_label"] = located["city"].fillna("–")
    located["volume_label"] = located["avg_daily_volume"].map(
        lambda v: f"{v:,.0f}" if pd.notna(v) else "no complete days"
    )
    fig = go.Figure(
        go.Scattermap(
            lat=located["latitude"],
            lon=located["longitude"],
            mode="markers",
            marker={"size": located["size"], "color": BAR_COLOR, "opacity": 0.7},
            customdata=located[
                ["station_id", "road_type", "area_type", "city_label", "volume_label", "pct_complete"]
            ],
            hovertemplate=(
                "<b>Station %{customdata[0]}</b><br>"
                "%{customdata[1]} · %{customdata[2]}<br>"
                "City: %{customdata[3]}<br>"
                "Avg daily volume: %{customdata[4]}<br>"
                "Coverage: %{customdata[5]:.0%}<extra></extra>"
            ),
        )
    )
    view = STATE_VIEW
    if city != ALL_STATE:
        c = cities.loc[city]
        view = {"lat": c["latitude"], "lon": c["longitude"], "zoom": c["map_zoom"]}
    fig.update_layout(
        map={
            "style": "carto-positron",
            "center": {"lat": view["lat"], "lon": view["lon"]},
            "zoom": view["zoom"],
        },
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        height=480,
        showlegend=False,
        # Keep the user's pan/zoom while changing road/area; reset it when the city changes
        uirevision=city,
    )
    return fig


def filter_by_stations(df: pd.DataFrame, s: pd.DataFrame) -> pd.DataFrame:
    return df.merge(s[KEYS], on=KEYS)


app = Dash(__name__, external_stylesheets=[dbc.themes.FLATLY], title="Georgia Traffic Volume")

app.layout = dbc.Container(
    [
        html.H2(f"Georgia traffic volume, {PERIOD}", className="mt-4 mb-1"),
        html.P(
            [
                "Hourly vehicle counts from permanent roadside counters · Source: ",
                html.A(
                    "FHWA TMAS via data.transportation.gov",
                    href="https://data.transportation.gov/resource/kv7k-jsg5",
                ),
                " · Averages use complete (24-hour) days only",
            ],
            style={"color": TEXT_SECONDARY},
        ),
        # Filters: one row above the charts
        dbc.Row(
            [
                dbc.Col(
                    [
                        dbc.Label("City"),
                        dcc.Dropdown(CITY_OPTIONS, ALL_STATE, id="city", clearable=False),
                    ],
                    md=4,
                ),
                dbc.Col(
                    [
                        dbc.Label("Road type"),
                        dcc.Dropdown(["All", *ROAD_TYPES], "All", id="road", clearable=False),
                    ],
                    md=4,
                ),
                dbc.Col(
                    [
                        dbc.Label("Area"),
                        dcc.Dropdown(["All", *AREA_TYPES], "All", id="area", clearable=False),
                    ],
                    md=3,
                ),
            ],
            className="mb-4",
        ),
        dbc.Row(id="kpis", className="mb-3"),
        html.H5("Counting stations"),
        html.P(
            "Dot size shows average daily volume. Cities include stations within a set radius of downtown "
            "(40 km for Atlanta metro).",
            style={"color": TEXT_SECONDARY},
        ),
        dcc.Graph(id="station-map", config={"displayModeBar": False, "scrollZoom": True}),
        html.P(id="map-note", style={"color": TEXT_SECONDARY, "fontSize": "0.85rem"}, className="mt-1 mb-4"),
        html.H5("Average hourly volume per station"),
        dcc.Graph(id="hourly-chart", config={"displayModeBar": False}),
        html.H5("Average daily volume per station, by month", className="mt-4"),
        dcc.Graph(id="monthly-chart", config={"displayModeBar": False}),
        html.Details(
            [
                html.Summary("Table view: chart data"),
                html.H6("Hourly", className="mt-2"),
                dash_table.DataTable(id="hourly-table", page_size=24),
                html.H6("Monthly", className="mt-3"),
                dash_table.DataTable(id="monthly-table", page_size=12),
            ],
            className="my-3",
        ),
        html.H5("Station coverage", className="mt-4"),
        html.P(
            "Share of days in the loaded period on which each counter reported all 24 hours. Low coverage stations still "
            "contribute their complete days to the averages above.",
            style={"color": TEXT_SECONDARY},
        ),
        dash_table.DataTable(
            id="station-table",
            page_size=15,
            sort_action="native",
            style_cell={"fontFamily": "system-ui, sans-serif", "textAlign": "left", "padding": "4px 8px"},
            style_header={"fontWeight": 600},
        ),
        html.Div(className="mb-5"),
    ]
)


@app.callback(
    Output("kpis", "children"),
    Output("station-map", "figure"),
    Output("map-note", "children"),
    Output("hourly-chart", "figure"),
    Output("monthly-chart", "figure"),
    Output("hourly-table", "data"),
    Output("monthly-table", "data"),
    Output("station-table", "data"),
    Output("station-table", "columns"),
    Input("city", "value"),
    Input("road", "value"),
    Input("area", "value"),
)
def update(city: str, road: str, area: str):
    s = filter_stations(road, area, city)
    h = filter_by_stations(hourly, s)
    m = filter_by_stations(monthly, s)

    # --- map ---------------------------------------------------------------------
    map_fig = station_map(s, city)
    unlocated = int((~s["has_location"]).sum())
    if city != ALL_STATE:
        map_note = (
            "Stations without a published location can't be placed in a city, "
            "so they're not included when a city is selected."
        )
    elif unlocated:
        map_note = (
            f"{unlocated} of {len(s)} stations in this selection have no published location, so they aren't "
            "on the map. They're still included in the charts and table."
        )
    else:
        map_note = ""

    # --- hourly profile: weekday vs weekend ------------------------------------
    hp = (
        h.groupby(["is_weekend", "hour_of_day"], as_index=False)[["total_volume", "station_hours"]]
        .sum()
        .assign(avg_volume=lambda d: d["total_volume"] / d["station_hours"])
    )
    hourly_fig = go.Figure()
    for is_weekend, name, color in [(False, "Weekday", WEEKDAY_COLOR), (True, "Weekend", WEEKEND_COLOR)]:
        d = hp[hp["is_weekend"] == is_weekend]
        hourly_fig.add_trace(
            go.Scatter(
                x=d["hour_of_day"],
                y=d["avg_volume"],
                name=name,
                mode="lines",
                line={"color": color, "width": 2},
                hovertemplate="%{y:,.0f} vehicles",
            )
        )
    # Direct labels where the two lines are farthest apart (their ends converge,
    # so end labels would collide). Text stays in text ink, not the series color.
    wide = hp.pivot(index="hour_of_day", columns="is_weekend", values="avg_volume")
    if {False, True} <= set(wide.columns) and not wide.empty:
        gap_hour = (wide[False] - wide[True]).abs().idxmax()
        weekday_higher = wide.loc[gap_hour, False] >= wide.loc[gap_hour, True]
        for is_weekend, name in [(False, "Weekday"), (True, "Weekend")]:
            above = weekday_higher != is_weekend  # higher line labeled above, lower below
            hourly_fig.add_annotation(
                x=gap_hour,
                y=wide.loc[gap_hour, is_weekend],
                text=name,
                showarrow=False,
                yanchor="bottom" if above else "top",
                yshift=6 if above else -6,
                font={"color": TEXT_PRIMARY},
            )
    base_layout(hourly_fig)
    hourly_fig.update_layout(
        hovermode="x unified",
        legend={"orientation": "h", "y": 1.12, "x": 0},
        xaxis={
            "tickmode": "array",
            "tickvals": [0, 3, 6, 9, 12, 15, 18, 21],
            "ticktext": ["12am", "3am", "6am", "9am", "12pm", "3pm", "6pm", "9pm"],
            "range": [-0.5, 23.5],
            "title": None,
        },
    )

    # --- monthly volume ------------------------------------------------------
    mv = (
        m.groupby("month", as_index=False)[["total_volume", "station_days"]]
        .sum()
        .assign(avg_daily=lambda d: d["total_volume"] / d["station_days"])
    )
    monthly_fig = go.Figure(
        go.Bar(
            x=[MONTHS[i - 1] for i in mv["month"]],
            y=mv["avg_daily"],
            marker={"color": BAR_COLOR, "cornerradius": 4},
            customdata=mv["station_days"],
            hovertemplate="%{x}: %{y:,.0f} vehicles/day<br>%{customdata:,} station-days<extra></extra>",
        )
    )
    base_layout(monthly_fig, height=300)
    monthly_fig.update_layout(bargap=0.25, showlegend=False)

    # --- KPIs ------------------------------------------------------------------
    total_days = m["station_days"].sum()
    avg_daily = m["total_volume"].sum() / total_days if total_days else 0
    weekday = hp[~hp["is_weekend"]]
    peak = weekday.loc[weekday["avg_volume"].idxmax()] if not weekday.empty else None
    peak_label = "–"
    if peak is not None:
        hour = int(peak["hour_of_day"])
        peak_label = f"{hour % 12 or 12} {'AM' if hour < 12 else 'PM'}"
    kpis = [
        kpi(
            "Stations reporting",
            f"{len(s):,}",
            f"{(s['pct_complete'] >= 0.9).sum():,} with 90%+ coverage",
        ),
        kpi("Avg daily volume per station", f"{avg_daily:,.0f}", "vehicles, both directions"),
        kpi(
            "Weekday peak hour",
            peak_label,
            f"{peak['avg_volume']:,.0f} vehicles/hour" if peak is not None else "",
        ),
    ]

    # --- tables ------------------------------------------------------------------
    hourly_table = (
        hp.assign(day_type=hp["is_weekend"].map({False: "Weekday", True: "Weekend"}))
        .pivot(index="hour_of_day", columns="day_type", values="avg_volume")
        .round(0)
        .reset_index()
        .to_dict("records")
    )
    monthly_table = mv.assign(month=[MONTHS[i - 1] for i in mv["month"]], avg_daily=mv["avg_daily"].round(0))[
        ["month", "avg_daily", "station_days"]
    ].to_dict("records")
    station_cols = [
        "station_id",
        "city",
        "road_type",
        "area_type",
        "complete_days",
        "pct_complete",
        "avg_daily_volume",
    ]
    station_rows = s.sort_values("avg_daily_volume", ascending=False)[station_cols]
    columns = [
        {"name": "Station", "id": "station_id"},
        {"name": "City", "id": "city"},
        {"name": "Road type", "id": "road_type"},
        {"name": "Area", "id": "area_type"},
        {"name": "Complete days", "id": "complete_days", "type": "numeric"},
        {
            "name": "Coverage",
            "id": "pct_complete",
            "type": "numeric",
            "format": dash_table.FormatTemplate.percentage(0),
        },
        {
            "name": "Avg daily volume",
            "id": "avg_daily_volume",
            "type": "numeric",
            "format": dash_table.Format.Format(group=","),
        },
    ]
    return (
        kpis,
        map_fig,
        map_note,
        hourly_fig,
        monthly_fig,
        hourly_table,
        monthly_table,
        station_rows.to_dict("records"),
        columns,
    )


if __name__ == "__main__":
    app.run(debug=True)
