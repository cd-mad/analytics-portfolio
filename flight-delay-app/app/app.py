"""US flight delays by airport and airline, day by day (BTS On-Time Performance).

Reads the marts that `docker compose run --rm dbt build` exports to data/marts/.
Run with:  uv run python app/app.py   ->  http://127.0.0.1:8050
"""

import os

import dash_bootstrap_components as dbc
import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, dash_table, dcc, html

from flight_delay_app.config import MARTS_DIR

# Matches app/assets/style.css (--ink, --muted, --rule)
TEXT_PRIMARY, TEXT_SECONDARY, GRID = "#1d232b", "#5f6b7a", "#e3e7ec"
FONT = {"color": TEXT_PRIMARY, "family": "'Public Sans', system-ui, sans-serif", "size": 13}
HOVER = {"bgcolor": "#ffffff", "bordercolor": GRID, "font": {"color": TEXT_PRIMARY, "family": FONT["family"]}}
# Categorical slots 1 and 2 of the portfolio palette, plus the context gray
BLUE, ORANGE, CONTEXT_GRAY = "#257de0", "#f47230", "#b4b4b4"
CHART_HEIGHT = 400
DEFAULT_AIRPORT = "PIT"
ALL_AIRLINES = "ALL"
MIN_FLIGHTS = 100  # airlines with fewer flights in the selection are left out of the comparison
FEW_A_DAY = 20  # below this many flights a typical day, one late flight moves the daily share a lot
DEFAULT_MONTHS = 3  # the page opens on the latest three months: a daily line over 34 months is unreadable
SIDES = {
    "dep": {
        "label": "Departures",
        "flights": "departures",
        "verb": "left",
        "base": "dep_flown",
        "from_to": "from",
    },
    "arr": {
        "label": "Arrivals",
        "flights": "arrivals",
        "verb": "arrived",
        "base": "arr_completed",
        "from_to": "at",
    },
}
# Delay causes in BTS order of size, with plain names
CAUSES = {
    "carrier": "Airline (crew, maintenance, cleaning, baggage, fueling)",
    "late_aircraft": "Late inbound aircraft",
    "nas": "Air traffic system (incl. ordinary weather)",
    "weather": "Extreme weather",
    "security": "Security",
}
CAUSE_SHORT = {
    "carrier": "Airline",
    "late_aircraft": "Late inbound aircraft",
    "nas": "Air traffic system",
    "weather": "Extreme weather",
    "security": "Security",
}
CANCEL_CODES = {
    "carrier": "airline",
    "weather": "weather",
    "nas": "air traffic system",
    "security": "security",
}
SOURCES = {
    "bts": "https://www.transtats.bts.gov/Fields.asp?gnoyr_VQ=FGJ",
    "causes": "https://www.bts.gov/topics/airlines-and-airports/understanding-reporting-causes-flight-delays-and-cancellations",
}

# --- Data -------------------------------------------------------------------

# About 1.4 million daily rows and 4.4 million histogram bins: codes become categories and
# counts the smallest integer type that holds them, which keeps both near 150 MB in memory.
daily = pd.read_parquet(MARTS_DIR / "mart_daily_airport_airline_delay")
daily["flight_date"] = pd.to_datetime(daily["flight_date"])
daily[["airport", "airline"]] = daily[["airport", "airline"]].astype("category")
for col in daily.columns.drop(["flight_date", "airport", "airline"]):
    daily[col] = pd.to_numeric(daily[col], downcast="integer")
histogram = pd.read_parquet(MARTS_DIR / "mart_monthly_delay_histogram")
histogram["month_start"] = pd.to_datetime(histogram["month_start"])
histogram[["airport", "airline", "direction"]] = histogram[["airport", "airline", "direction"]].astype(
    "category"
)
histogram["delay_minutes"] = histogram["delay_minutes"].astype("int16")
histogram["flights"] = pd.to_numeric(histogram["flights"], downcast="integer")
airports = pd.read_parquet(MARTS_DIR / "dim_airport").set_index("airport").sort_index()
airlines = pd.read_parquet(MARTS_DIR / "dim_airline").set_index("airline")

# Split once by airport, so a callback only touches one airport's rows
DAILY = {
    a: g.drop(columns="airport").reset_index(drop=True) for a, g in daily.groupby("airport", observed=True)
}
HIST = {
    key: g.drop(columns=["airport", "direction"]).reset_index(drop=True)
    for key, g in histogram.groupby(["airport", "direction"], observed=True)
}
FIRST_DATE, LAST_DATE = daily["flight_date"].min(), daily["flight_date"].max()
HIST_MIN, HIST_MAX = int(histogram["delay_minutes"].min()), int(histogram["delay_minutes"].max())
TOTAL_FLIGHTS = int(daily["dep_flights"].sum())
del daily, histogram

AIRPORT_OPTIONS = [
    {"label": f"{code} · {r.airport_name}", "value": code} for code, r in airports.iterrows() if code in DAILY
]


def fmt_int(v) -> str:
    return f"{int(v):,}"


def fmt_date(d) -> str:
    d = pd.Timestamp(d)
    return f"{d:%b} {d.day}, {d.year}"


def fmt_span(start, end) -> str:
    return f"{fmt_date(start)} – {fmt_date(end)}"


def share(part, whole) -> float | None:
    return part / whole if whole else None


def small_pct(v: float) -> str:
    """A share as a whole percent, without rounding a small nonzero share to 0%."""
    return "under 1%" if 0 < v < 0.005 else f"{v:.0%}"


def fmt_pct(v) -> str:
    return "–" if v is None or pd.isna(v) else f"{v:.1%}"


def fmt_min(v) -> str:
    return "–" if v is None or pd.isna(v) else f"{v:.1f} min"


def airline_name(code: str) -> str:
    return airlines["airline_name"].get(code, code)


def airport_label(code: str) -> str:
    return f"{code} ({airports.loc[code, 'airport_name']})"


def axis_label(name: str, detail: str) -> str:
    """A bar's axis label: its name, with a smaller gray detail line under it."""
    return f"{name}<br><span style='font-size:11px;color:{TEXT_SECONDARY}'>{detail}</span>"


def base_layout(fig: go.Figure, height: int = CHART_HEIGHT) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin={"l": 8, "r": 8, "t": 16, "b": 8},
        font=FONT,
        hoverlabel=HOVER,
        showlegend=False,
        bargap=0.3,
    )
    fig.update_xaxes(showgrid=False, linecolor=GRID, ticks="")
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


def empty_figure(message: str) -> go.Figure:
    fig = base_layout(go.Figure(), height=160)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    fig.add_annotation(
        text=message,
        showarrow=False,
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        font={"color": TEXT_SECONDARY},
    )
    return fig


def selection(airport: str, start, end, airline: str) -> pd.DataFrame:
    rows = DAILY[airport]
    rows = rows[(rows["flight_date"] >= start) & (rows["flight_date"] <= end)]
    if airline != ALL_AIRLINES:
        rows = rows[rows["airline"] == airline]
    return rows


def whole_months(start: pd.Timestamp, end: pd.Timestamp) -> bool:
    """True when the dates cover whole calendar months, which is all the median can use."""
    return start.day == 1 and (end + pd.Timedelta(days=1)).day == 1


def median_delay(airport: str, side: str, start, end, airline: str | None) -> float | None:
    """Median signed delay (negative = early) from the monthly histogram, for whole months."""
    h = HIST.get((airport, "departure" if side == "dep" else "arrival"))
    if h is None:
        return None
    h = h[(h["month_start"] >= start) & (h["month_start"] <= end)]
    if airline:
        h = h[h["airline"] == airline]
    counts = h.groupby("delay_minutes")["flights"].sum().sort_index()
    n = int(counts.sum())
    if n == 0:
        return None
    cumulative = counts.cumsum()
    # The middle flight (two middle flights when n is even), counting from the earliest
    lower = cumulative.index[cumulative.searchsorted((n + 1) // 2)]
    upper = cumulative.index[cumulative.searchsorted(n // 2 + 1)]
    return (lower + upper) / 2


def median_label(v: float | None) -> str:
    if v is None:
        return "–"
    if v <= HIST_MIN:
        return f"{-HIST_MIN} min or more early"
    if v >= HIST_MAX:
        return f"{HIST_MAX} min or more late"
    if v < 0:
        return f"{-v:g} min early"
    return "on time" if v == 0 else f"{v:g} min late"


# --- KPIs -------------------------------------------------------------------


def kpis(rows: pd.DataFrame, side: str, airport: str, airline: str) -> list:
    s = SIDES[side]
    flights, base = int(rows[f"{side}_flights"].sum()), int(rows[s["base"]].sum())
    late, minutes = int(rows[f"{side}_late_15"].sum()), int(rows[f"{side}_delay_minutes"].sum())
    cancelled = int(rows[f"{side}_cancelled"].sum())
    who = "" if airline == ALL_AIRLINES else f"{airline_name(airline)} "
    base_note = f"of {fmt_int(base)} {s['flights']} that {s['verb']}"
    if side == "arr":
        diverted = int(rows["arr_diverted"].sum())
        base_note += f" ({fmt_int(diverted)} diverted left out)" if diverted else ""
    return [
        kpi(
            f"Scheduled {s['flights']}",
            fmt_int(flights),
            f"{who}flights {s['from_to']} {airport}" if side == "dep" else f"{who}flights into {airport}",
        ),
        kpi("Share 15+ minutes late", fmt_pct(share(late, base)), base_note),
        kpi("Average minutes late", fmt_min(share(minutes, base)), "per flight, early flights count as 0"),
        kpi(
            "Cancellations",
            fmt_int(cancelled),
            f"{fmt_pct(share(cancelled, flights))} of scheduled flights",
        ),
    ]


def kpi(label: str, value: str, note: str = "") -> html.Div:
    return html.Div(
        [
            html.Div(label, className="kpi-label"),
            html.Div(value, className="kpi-value"),
            html.Div(note, className="kpi-note"),
        ],
        className="kpi",
    )


# --- Daily share late -------------------------------------------------------


def per_day(rows: pd.DataFrame, side: str, start, end) -> pd.DataFrame:
    base = SIDES[side]["base"]
    d = rows.groupby("flight_date", observed=True)[[base, f"{side}_late_15", f"{side}_flights"]].sum()
    # Every day in the range, so a day without flights is a gap, not a line drawn across it
    d = d.reindex(pd.date_range(start, end, name="flight_date"), fill_value=0)
    d["share_late"] = (d[f"{side}_late_15"] / d[base]).where(d[base] > 0)
    return d.reset_index()


def daily_chart(airport: str, side: str, start, end, airline: str) -> tuple[go.Figure, list, list]:
    s = SIDES[side]
    everyone = per_day(selection(airport, start, end, ALL_AIRLINES), side, start, end)
    lines = [("All airlines", everyone, BLUE, 1.6)]
    if airline != ALL_AIRLINES:
        lines = [
            ("All airlines", everyone, CONTEXT_GRAY, 1.2),
            (
                airline_name(airline),
                per_day(selection(airport, start, end, airline), side, start, end),
                BLUE,
                1.6,
            ),
        ]
    if everyone[s["base"]].sum() == 0:
        a = airports.loc[airport]
        hint = (
            f"No {s['flights']} at {airport} in these dates. Its flights in this data run from "
            f"{fmt_date(a['first_flight_date'])} to {fmt_date(a['last_flight_date'])}."
        )
        return empty_figure(f"No {s['flights']} at {airport} in these dates"), [hint], []

    fig = go.Figure()
    for name, d, color, width in lines:
        fig.add_trace(
            go.Scatter(
                x=d["flight_date"],
                y=d["share_late"],
                mode="lines",
                line={"color": color, "width": width},
                name=name,
                customdata=list(zip(d[f"{side}_late_15"], d[s["base"]], strict=True)),
                hovertemplate=(
                    f"{name}: %{{y:.0%}} late (%{{customdata[0]:,}} of %{{customdata[1]:,}} flights)<extra></extra>"
                ),
            )
        )
    base_layout(fig)
    fig.update_layout(hovermode="x unified", showlegend=airline != ALL_AIRLINES)
    fig.update_layout(legend={"orientation": "h", "y": 1.08, "x": 0, "font": {"color": TEXT_PRIMARY}})
    fig.update_xaxes(hoverformat="%a %b %-d, %Y")
    fig.update_yaxes(tickformat=".0%", rangemode="tozero")

    focus = lines[-1][1]
    flown = focus[s["base"]]
    summary = [
        f"Each point is one day: the share of {s['flights']} {s['from_to']} {airport} that {s['verb']} 15 or more "
        "minutes late."
    ]
    typical = flown[flown > 0].median() if (flown > 0).any() else 0
    if typical < FEW_A_DAY:
        who = airport if airline == ALL_AIRLINES else f"{airline_name(airline)} at {airport}"
        summary.append(
            html.B(
                f" {who} has about {typical:.0f} {s['flights']} on a typical day with flights, so one late "
                "flight moves the line a lot."
            )
        )
    worst = focus.loc[focus["share_late"].idxmax()] if focus["share_late"].notna().any() else None
    if worst is not None:
        summary.append(
            f" Worst day in the selection: {fmt_date(worst['flight_date'])}, "
            f"{worst['share_late']:.0%} late ({fmt_int(worst[f'{side}_late_15'])} of {fmt_int(worst[s['base']])})."
        )
    table_rows = everyone[["flight_date", s["base"], f"{side}_late_15", "share_late"]].rename(
        columns={s["base"]: "flown", f"{side}_late_15": "late_15"}
    )
    if airline != ALL_AIRLINES:
        table_rows = table_rows.merge(
            focus[["flight_date", s["base"], f"{side}_late_15", "share_late"]].rename(
                columns={
                    s["base"]: "airline_flown",
                    f"{side}_late_15": "airline_late_15",
                    "share_late": "airline_share",
                }
            ),
            on="flight_date",
        )
    table_rows["flight_date"] = table_rows["flight_date"].dt.strftime("%Y-%m-%d")
    for c in ("share_late", "airline_share"):
        if c in table_rows:
            table_rows[c] = table_rows[c].map(fmt_pct)
    return fig, summary, table_rows.to_dict("records")


# --- Airline comparison -----------------------------------------------------


def airline_chart(airport: str, side: str, start, end, airline: str) -> tuple[go.Figure, list, list]:
    s = SIDES[side]
    rows = selection(airport, start, end, ALL_AIRLINES)
    cols = [f"{side}_flights", s["base"], f"{side}_delay_minutes", f"{side}_late_15", f"{side}_cancelled"]
    by = rows.groupby("airline", observed=True)[cols].sum()
    if by[s["base"]].sum() == 0:
        return empty_figure(f"No {s['flights']} at {airport} in these dates"), [], []
    by.index = by.index.astype(str)
    by.loc[ALL_AIRLINES] = by.sum()
    by["avg_late"] = by[f"{side}_delay_minutes"] / by[s["base"]]
    by["share_late"] = by[f"{side}_late_15"] / by[s["base"]]
    show_median = whole_months(start, end)
    if show_median:
        by["median"] = [
            median_delay(airport, side, start, end, None if a == ALL_AIRLINES else a) for a in by.index
        ]
    ranked = by[(by[s["base"]] >= MIN_FLIGHTS) & (by.index != ALL_AIRLINES)].sort_values("avg_late")
    small = by[(by[s["base"]] < MIN_FLIGHTS) & (by.index != ALL_AIRLINES)]
    # Top to bottom: all airlines, then each airline from the most minutes late to the least
    plot = by.loc[[ALL_AIRLINES, *ranked.index[::-1]]]
    names = ["All airlines" if a == ALL_AIRLINES else airline_name(a) for a in plot.index]
    # Two-line axis labels (name, then flight count) keep the bar text short enough for a phone
    labels = [
        axis_label(name, f"{fmt_int(n)} flights") for name, n in zip(names, plot[s["base"]], strict=True)
    ]

    def bar_color(a: str) -> str:
        if a == ALL_AIRLINES:
            return CONTEXT_GRAY
        return BLUE if airline in (ALL_AIRLINES, a) else CONTEXT_GRAY

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            y=labels,
            x=plot["avg_late"],
            orientation="h",
            marker={"color": [bar_color(a) for a in plot.index], "cornerradius": 4},
            text=[f"{v:.1f} min" for v in plot["avg_late"]],
            textposition="outside",
            cliponaxis=False,
            textfont={"color": TEXT_PRIMARY, "size": 12},
            customdata=list(zip(plot[s["base"]], plot["share_late"], names, strict=True)),
            hovertemplate=(
                "%{customdata[2]}: %{x:.1f} minutes late on average (early = 0), "
                "%{customdata[1]:.1%} 15+ minutes late, %{customdata[0]:,} flights<extra></extra>"
            ),
            name="Average minutes late",
        )
    )
    if show_median:
        fig.add_trace(
            go.Scatter(
                y=labels,
                x=plot["median"].clip(HIST_MIN, HIST_MAX),
                mode="markers",
                marker={
                    "symbol": "diamond",
                    "size": 11,
                    "color": ORANGE,
                    "line": {"color": "#ffffff", "width": 1},
                },
                customdata=list(zip(names, [median_label(v) for v in plot["median"]], strict=True)),
                hovertemplate="%{customdata[0]}: median flight %{customdata[1]}<extra></extra>",
                name="Median",
            )
        )
    height = max(260, 46 * len(plot) + 60)
    base_layout(fig, height=height)
    fig.update_layout(margin={"l": 8, "r": 64, "t": 16, "b": 8}, hovermode="closest")
    fig.update_xaxes(
        showgrid=True, gridcolor=GRID, zeroline=True, zerolinecolor=TEXT_SECONDARY, title_text="minutes"
    )
    fig.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)")

    notes = []
    if not show_median:
        notes.append(
            "The median is shown only for whole calendar months; pick dates from the 1st of a month to the "
            "last day of a month to see it. "
        )
    if len(small):
        notes.append(
            f"Left out with fewer than {MIN_FLIGHTS} {s['flights']} in these dates: "
            + ", ".join(f"{airline_name(a)} ({fmt_int(n)})" for a, n in small[s["base"]].items())
            + "."
        )
    table_rows = [
        {
            "airline": "All airlines" if a == ALL_AIRLINES else airline_name(a),
            "flights": int(r[f"{side}_flights"]),
            "flown": int(r[s["base"]]),
            "avg_late": f"{r['avg_late']:.1f}",
            "median": median_label(r["median"]) if show_median else "–",
            "share_late": fmt_pct(r["share_late"]),
            "cancelled": int(r[f"{side}_cancelled"]),
        }
        for a, r in by.loc[[ALL_AIRLINES, *ranked.index, *small.index]].iterrows()
    ]
    return fig, notes, table_rows


def airline_key(show_median: bool) -> list:
    items = [
        html.Span(
            [
                html.Span(className="swatch", style={"background": BLUE, "height": "11px"}),
                "Average minutes late (early flights count as 0)",
            ],
            className="key-item",
        )
    ]
    if show_median:
        items.append(
            html.Span(
                [
                    html.Span("◆", style={"color": ORANGE, "fontSize": "15px"}),
                    "Median flight (left of 0 = early)",
                ],
                className="key-item",
            )
        )
    return items


# --- Delay causes -----------------------------------------------------------


def cause_chart(rows: pd.DataFrame, side: str, airport: str) -> tuple[go.Figure, list, list]:
    minutes = pd.Series({k: int(rows[f"{side}_cause_{k}_minutes"].sum()) for k in CAUSES})
    minutes = minutes.sort_values(ascending=False)
    late = int(rows["dep_arr_late_15" if side == "dep" else "arr_late_15"].sum())
    total = int(minutes.sum())
    cancels = {k: int(rows[f"{side}_cancelled_{k}"].sum()) for k in CANCEL_CODES}
    cancel_text = (
        "Cancellations by reason: "
        + ", ".join(f"{CANCEL_CODES[k]} {fmt_int(v)}" for k, v in cancels.items())
        + "."
    )
    if total == 0:
        return empty_figure("No flights 15+ minutes late in this selection"), [cancel_text], []
    shares = minutes / total
    labels = [axis_label(CAUSE_SHORT[k], f"{fmt_int(m)} min") for k, m in minutes.items()]
    fig = go.Figure(
        go.Bar(
            y=labels,
            x=minutes,
            orientation="h",
            marker={"color": BLUE, "cornerradius": 4},
            text=[small_pct(p) for p in shares],
            textposition="outside",
            cliponaxis=False,
            textfont={"color": TEXT_PRIMARY, "size": 12},
            customdata=list(zip([CAUSES[k] for k in minutes.index], shares, strict=True)),
            hovertemplate="%{customdata[0]}: %{x:,} minutes of delay, %{customdata[1]:.0%} of the total<extra></extra>",
        )
    )
    base_layout(fig, height=320)
    fig.update_layout(margin={"l": 8, "r": 72, "t": 16, "b": 8})
    fig.update_xaxes(showgrid=True, gridcolor=GRID, tickformat=",", nticks=5, title_text="minutes of delay")
    fig.update_yaxes(autorange="reversed")
    whose = (
        f"{fmt_int(late)} flights leaving {airport} that reached their destination 15+ minutes late"
        if side == "dep"
        else f"{fmt_int(late)} flights that arrived at {airport} 15+ minutes late"
    )
    summary = [
        f"Minutes of delay airlines attributed to each cause, for the {whose} ({fmt_int(total)} minutes in all). ",
        cancel_text,
    ]
    table_rows = [
        {"cause": CAUSES[k], "minutes": int(m), "share": fmt_pct(p)}
        for k, m, p in zip(minutes.index, minutes, shares, strict=True)
    ]
    return fig, summary, table_rows


# --- Page ---------------------------------------------------------------------

FONTS = "https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700&display=swap"
app = Dash(
    __name__,
    external_stylesheets=[dbc.themes.BOOTSTRAP, FONTS],
    title="US Flight Delays by Airport and Airline",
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
    "style_table": {"overflowX": "auto"},
}
NUM = {"type": "numeric", "format": dash_table.Format.Format(group=",")}


def table(id_: str, columns: list[tuple[str, str, bool]], page_size: int | None = None) -> html.Details:
    extra = {"page_size": page_size} if page_size else {}
    return html.Details(
        [
            html.Summary("Table view"),
            dash_table.DataTable(
                id=id_,
                columns=[
                    {"name": name, "id": col, **(NUM if numeric else {})} for name, col, numeric in columns
                ],
                **TABLE_STYLE,
                **extra,
            ),
        ]
    )


def section(title, *children, description=None) -> html.Section:
    head = [html.H2(title)]
    if description is not None:
        head.append(html.P(description, className="description"))
    return html.Section([html.Div(head, className="section-head"), *children], className="section")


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


def control(label: str, child, html_for: str | None = None, class_name: str = "control") -> html.Div:
    return html.Div(
        [html.Label(label, className="control-label", htmlFor=html_for), child], className=class_name
    )


PERIOD = f"{FIRST_DATE:%B %Y} – {LAST_DATE:%B %Y}"
# Airlines whose reports stop before the last month (e.g. a merger or a shutdown)
_stopped = airlines[pd.to_datetime(airlines["last_flight_date"]) < LAST_DATE - pd.Timedelta(days=27)]
AIRLINE_CHANGES = (
    "Airlines that stop reporting partway: "
    + ", ".join(
        f"{r.airline_name} (last flights {pd.Timestamp(r.last_flight_date):%B %Y})"
        for r in _stopped.sort_values("last_flight_date").itertuples()
    )
    + ", so an airport's mix of airlines changes over the period."
    if len(_stopped)
    else ""
)
DEFAULT_START = (LAST_DATE - pd.DateOffset(months=DEFAULT_MONTHS - 1)).replace(day=1)

app.layout = html.Div(
    [
        html.Header(
            [
                html.H1("How late are US flights?"),
                html.P(
                    [
                        f"Every domestic flight by the airlines that report on-time data to the US Department of "
                        f"Transportation, {PERIOD}: {TOTAL_FLIGHTS / 1e6:.1f} million flights. Pick an airport to see "
                        "how often its departures or arrivals ran late, day by day and airline by airline. Data: ",
                        html.A(
                            "BTS Reporting Carrier On-Time Performance", href=SOURCES["bts"], target="_blank"
                        ),
                        ".",
                    ],
                    className="subtitle",
                ),
            ],
            className="masthead wrap",
        ),
        html.Div(
            html.Div(
                [
                    control(
                        "Airport",
                        dcc.Dropdown(AIRPORT_OPTIONS, DEFAULT_AIRPORT, id="airport", clearable=False),
                        "airport",
                        "control control-street",
                    ),
                    control(
                        "Flights",
                        segmented(
                            "side", [{"label": v["label"], "value": k} for k, v in SIDES.items()], "dep"
                        ),
                    ),
                    control(
                        "Airline",
                        dcc.Dropdown(id="airline", value=ALL_AIRLINES, clearable=False),
                        "airline",
                        "control control-street",
                    ),
                    control(
                        "Dates",
                        dcc.DatePickerRange(
                            id="dates",
                            min_date_allowed=FIRST_DATE.date(),
                            max_date_allowed=LAST_DATE.date(),
                            start_date=DEFAULT_START.date(),
                            end_date=LAST_DATE.date(),
                            initial_visible_month=LAST_DATE.date(),
                            display_format="MMM D, YYYY",
                            minimum_nights=0,
                        ),
                    ),
                ],
                className="controls wrap",
            ),
            className="control-bar",
        ),
        html.Main(
            [
                html.Div(id="kpis", className="kpis"),
                section(
                    "Share of flights 15+ minutes late, day by day",
                    html.P(id="daily-summary", className="summary"),
                    dcc.Graph(id="daily-chart", config={"displayModeBar": False}),
                    table(
                        "daily-table",
                        [
                            ("Date", "flight_date", False),
                            ("Flights (all airlines)", "flown", True),
                            ("15+ min late", "late_15", True),
                            ("Share late", "share_late", False),
                            ("Flights (airline)", "airline_flown", True),
                            ("15+ min late (airline)", "airline_late_15", True),
                            ("Share late (airline)", "airline_share", False),
                        ],
                        page_size=31,
                    ),
                    description=(
                        "All airlines at the airport first; pick an airline to put its line over them. "
                        "The 15-minute mark is the government's on-time standard. The page opens on the latest "
                        f"three months; widen the dates to go back to {FIRST_DATE:%B %Y}."
                    ),
                ),
                section(
                    "Airlines compared",
                    html.Div(id="airline-key", className="volume-key"),
                    dcc.Graph(id="airline-chart", config={"displayModeBar": False}),
                    html.P(id="airline-notes", className="note"),
                    table(
                        "airline-table",
                        [
                            ("Airline", "airline", False),
                            ("Scheduled", "flights", True),
                            ("Flown (delay base)", "flown", True),
                            ("Average minutes late", "avg_late", False),
                            ("Median flight", "median", False),
                            ("Share 15+ min late", "share_late", False),
                            ("Cancelled", "cancelled", True),
                        ],
                    ),
                    description=html.Span(id="airline-description"),
                ),
                section(
                    "What delayed them",
                    html.P(id="cause-summary", className="summary"),
                    dcc.Graph(id="cause-chart", config={"displayModeBar": False}),
                    table(
                        "cause-table",
                        [
                            ("Cause", "cause", False),
                            ("Minutes of delay", "minutes", True),
                            ("Share", "share", False),
                        ],
                    ),
                    description=(
                        "Airlines report the cause of each flight that arrives 15 or more minutes late, in minutes. "
                        "Airline means crew, maintenance, cleaning, baggage or fueling; late inbound aircraft means "
                        "the plane arrived late from its previous flight. Ordinary bad weather is counted under the "
                        "air traffic system; only extreme weather has its own cause."
                    ),
                ),
                section(
                    "About the data",
                    html.Ul(
                        [
                            html.Li(
                                [
                                    "Source: the Bureau of Transportation Statistics' ",
                                    html.A(
                                        "Reporting Carrier On-Time Performance",
                                        href=SOURCES["bts"],
                                        target="_blank",
                                    ),
                                    f" files, one per month, {PERIOD}. They cover domestic flights by the airlines "
                                    "large enough to have to report (at least 0.5% of US domestic passenger revenue), "
                                    "not every airline: small and charter carriers and foreign airlines are missing.",
                                ]
                            ),
                            html.Li(
                                "Regional airlines appear under their own names. SkyWest, Republic, Envoy, PSA and "
                                "Endeavor fly under American Eagle, Delta Connection and United Express brands, so a "
                                "trip booked with a major airline can be listed here under a regional one. "
                                + AIRLINE_CHANGES
                            ),
                            html.Li(
                                "Days are the scheduled departure date in local time, for both sides: an overnight "
                                "flight's arrival counts on the day it left. Departure delay belongs to the airport "
                                "a flight leaves; arrival delay to the airport it arrives at."
                            ),
                            html.Li(
                                "Cancelled flights count as scheduled flights and cancellations, never in delay "
                                "figures. Diverted flights count in departure delay but not in arrival delay. "
                                "Average minutes late counts early flights as 0; the median counts them as negative "
                                "(early)."
                            ),
                            html.Li(
                                [
                                    "Delay causes are reported only for flights that arrived 15+ minutes late, so they "
                                    "don't cover smaller delays. Ordinary weather is counted under the air traffic "
                                    "system; the weather cause is extreme weather only (",
                                    html.A("BTS definitions", href=SOURCES["causes"], target="_blank"),
                                    ").",
                                ]
                            ),
                            html.Li(
                                f"Small groups swing widely: one late flight on a day with one flight is 100% late. "
                                f"Airlines with fewer than {MIN_FLIGHTS} flights in the selected dates are left out of "
                                "the comparison. The median is worked out from monthly counts, so it appears only "
                                f"when the dates cover whole months; flights more than {-HIST_MIN} minutes early or "
                                f"{HIST_MAX} minutes late are counted at those limits, which only matters if the "
                                "middle flight is beyond them."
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
    Output("airline", "options"),
    Output("airline", "value"),
    Input("airport", "value"),
    Input("airline", "value"),
)
def airline_options(airport: str, current: str):
    """The airline list holds the airlines that fly at the airport, biggest first."""
    counts = (
        DAILY[airport].groupby("airline", observed=True)[["dep_flights", "arr_flights"]].sum().sum(axis=1)
    )
    counts = counts[counts > 0].sort_values(ascending=False)
    options = [{"label": "All airlines", "value": ALL_AIRLINES}] + [
        {"label": f"{a} · {airline_name(a)}", "value": a} for a in counts.index
    ]
    value = current if current in counts.index else ALL_AIRLINES
    return options, value


@app.callback(
    Output("kpis", "children"),
    Output("daily-chart", "figure"),
    Output("daily-summary", "children"),
    Output("daily-table", "data"),
    Output("airline-chart", "figure"),
    Output("airline-key", "children"),
    Output("airline-notes", "children"),
    Output("airline-table", "data"),
    Output("airline-description", "children"),
    Output("cause-chart", "figure"),
    Output("cause-summary", "children"),
    Output("cause-table", "data"),
    Input("airport", "value"),
    Input("side", "value"),
    Input("airline", "value"),
    Input("dates", "start_date"),
    Input("dates", "end_date"),
)
def update(airport: str, side: str, airline: str, start_date: str, end_date: str):
    start = pd.Timestamp(start_date or FIRST_DATE)
    end = pd.Timestamp(end_date or LAST_DATE)
    if end < start:
        start, end = end, start
    rows = selection(airport, start, end, airline)
    s = SIDES[side]
    daily_fig, daily_summary, daily_rows = daily_chart(airport, side, start, end, airline)
    airline_fig, airline_notes, airline_rows = airline_chart(airport, side, start, end, airline)
    cause_fig, cause_summary, cause_rows = cause_chart(rows, side, airport)
    description = (
        f"Average minutes late for {s['flights']} {s['from_to']} {airport_label(airport)}, "
        f"{fmt_span(start, end)}, with each airline's flight count. Worst on top."
    )
    return (
        kpis(rows, side, airport, airline),
        daily_fig,
        daily_summary,
        daily_rows,
        airline_fig,
        airline_key(whole_months(start, end)),
        airline_notes,
        airline_rows,
        description,
        cause_fig,
        cause_summary,
        cause_rows,
    )


if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=8050, debug=False)
