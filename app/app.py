"""Starter Dash app: reads a mart built by scripts/build_marts.py.

Run with:  uv run python app/app.py   ->  http://127.0.0.1:8050
"""

import dash_bootstrap_components as dbc
import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, dash_table, dcc, html

from analytics_portfolio.config import MARTS_DIR

# Validated categorical slots 1-3 (light mode); color follows the region, never its rank.
REGION_COLORS = {
    "North America": "#257de0",
    "Europe": "#f47230",
    "Asia Pacific": "#00b894",
}
TEXT_PRIMARY, TEXT_SECONDARY, GRID = "#191919", "#666666", "#e6e6e6"

df = pd.read_parquet(MARTS_DIR / "monthly_revenue_by_region.parquet")
df["month"] = pd.to_datetime(df["month"])
regions = [r for r in REGION_COLORS if r in set(df["region"])]

app = Dash(__name__, external_stylesheets=[dbc.themes.FLATLY], title="Analytics Portfolio")

app.layout = dbc.Container(
    [
        html.H2("Monthly revenue by region", className="mt-4"),
        html.P("Synthetic sample data · built with Spark SQL over Parquet", style={"color": TEXT_SECONDARY}),
        dcc.Checklist(
            id="region-filter",
            options=regions,
            value=regions,
            inline=True,
            inputStyle={"marginRight": "6px", "marginLeft": "16px"},
        ),
        html.Div(id="kpi", className="my-3"),
        dcc.Graph(id="revenue-chart", config={"displayModeBar": False}),
        html.Details(
            [
                html.Summary("Table view"),
                dash_table.DataTable(
                    id="revenue-table",
                    page_size=12,
                    style_cell={"fontFamily": "inherit", "textAlign": "left"},
                ),
            ],
            className="my-3",
        ),
    ],
    fluid=False,
)


@app.callback(
    Output("revenue-chart", "figure"),
    Output("kpi", "children"),
    Output("revenue-table", "data"),
    Input("region-filter", "value"),
)
def update(selected: list[str]):
    sub = df[df["region"].isin(selected)]

    fig = go.Figure()
    for region in regions:  # fixed order -> stable colors when filtering
        if region not in selected:
            continue
        r = sub[sub["region"] == region]
        fig.add_trace(
            go.Scatter(
                x=r["month"],
                y=r["revenue"],
                name=region,
                mode="lines",
                line={"color": REGION_COLORS[region], "width": 2},
                hovertemplate="%{y:$,.0f}",
            )
        )
    fig.update_layout(
        template="plotly_white",
        height=420,
        margin={"l": 10, "r": 10, "t": 10, "b": 10},
        hovermode="x unified",
        font={"color": TEXT_PRIMARY},
        legend={"orientation": "h", "y": 1.08, "x": 0},
        yaxis={"tickprefix": "$", "tickformat": ",.2s", "gridcolor": GRID, "rangemode": "tozero"},
        xaxis={"showgrid": False, "hoverformat": "%b %Y"},
    )

    total = sub["revenue"].sum()
    kpi = html.Div(
        [
            html.Div("Total revenue", style={"color": TEXT_SECONDARY}),
            html.Div(f"${total:,.0f}", style={"fontSize": "2rem", "fontWeight": 600}),
        ]
    )

    table = sub.assign(month=sub["month"].dt.strftime("%Y-%m")).to_dict("records")
    return fig, kpi, table


if __name__ == "__main__":
    app.run(debug=True)
