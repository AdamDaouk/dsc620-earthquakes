"""The dashboard. It answers the question from the warehouse only (data/warehouse.db, opened
read-only), in two separate sections: the region, and Lebanon. The filters at the top
(years, magnitude bands, aftershocks) apply to every number, chart and table below them.

Run:  python dashboard/app.py    then open http://127.0.0.1:8050 in a browser.
"""

import sqlite3
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, dcc, html

WAREHOUSE = Path(__file__).resolve().parent.parent / "data" / "warehouse.db"

# Colours, checked with a colour-vision palette validator: blue for earthquakes, orange for
# aftershocks, and for the magnitude bands one blue from light (weaker) to dark (stronger).
BLUE, ORANGE = "#2a78d6", "#eb6834"
BAND_COLORS = {1: "#86b6ef", 2: "#3987e5", 3: "#1c5cab", 4: "#0d366b"}
BAND_SIZES = {1: 7, 2: 10, 3: 14, 4: 19}            # the marker also grows with the band
SURFACE, GRID, AXIS, INK, MUTED = "#fcfcfb", "#e1e0d9", "#c3c2b7", "#0b0b0b", "#6b6a66"
LAND = "#efeee9"
FONT = "system-ui, Segoe UI, sans-serif"

# The region box of rule R1 (32 to 43 N, 25 to 45 E), drawn on the map with a point every
# degree, so that its edges follow the parallels and meridians and not great circles
BOX = ([(32, lon) for lon in range(25, 46)] + [(lat, 45) for lat in range(32, 44)]
       + [(43, lon) for lon in range(45, 24, -1)] + [(lat, 25) for lat in range(43, 31, -1)])

# One star join: every earthquake with its date, nearest town and nearest Lebanese place
EVENTS_QUERY = """
    SELECT f.event_id, f.time_utc, d.date, d.year, f.magnitude, f.mag_type, f.depth_km,
           f.latitude, f.longitude, f.band_key, f.town_key, t.name AS town, t.country_code,
           f.distance_to_town_km, p.name AS lebanese_place, f.distance_to_lebanon_km,
           f.near_lebanon, f.is_aftershock
    FROM fact_earthquake AS f
    JOIN dim_date AS d ON d.date_key = f.date_key
    JOIN dim_town AS t ON t.town_key = f.town_key
    JOIN dim_lebanese_place AS p ON p.lb_place_key = f.lb_place_key
"""

LEBANON_TITLES = ["Date (UTC)", "Magnitude", "Type", "Depth (km)", "Nearest Lebanese place", "Distance (km)",
                  "Nearest town of 1,000+ people"]


def read_warehouse(query):
    """Run a query on the warehouse, opened read-only: the dashboard never writes to it."""
    connection = sqlite3.connect(WAREHOUSE.as_uri() + "?mode=ro", uri=True)
    try:
        return pd.read_sql_query(query, connection)
    finally:
        connection.close()


def filter_events(years, bands, aftershocks):
    """The earthquakes that match the filters. The warehouse is read again each time, so a
    new pipeline run shows as soon as the page is refreshed."""
    events = read_warehouse(EVENTS_QUERY)
    keep = events["year"].between(years[0], years[1]) & events["band_key"].isin(bands)
    if aftershocks == "exclude":
        keep = keep & (events["is_aftershock"] == 0)
    return events[keep]


def per_year_counts(events, years, column):
    """Earthquakes per year, in two columns: column = 0 and column = 1 (a 0/1 flag).
    Every year of the range is there, zeros included."""
    counts = events.groupby(["year", column]).size().unstack(fill_value=0)
    return counts.reindex(index=range(years[0], years[1] + 1), columns=[0, 1], fill_value=0)


# ------------------------------------------------------------------- charts
def style(figure, height):
    """The shared look: light surface, hairline grid, system font, little ink besides the data."""
    figure.update_layout(height=height, margin=dict(l=8, r=8, t=8, b=8), paper_bgcolor=SURFACE,
                         plot_bgcolor=SURFACE, font=dict(family=FONT, size=13, color=INK),
                         legend=dict(orientation="h", x=0, y=1.0, yanchor="bottom"), hoverlabel=dict(bgcolor="white"))
    figure.update_xaxes(showgrid=False, linecolor=AXIS, tickfont=dict(color=MUTED))
    figure.update_yaxes(gridcolor=GRID, linecolor=AXIS, tickfont=dict(color=MUTED), zeroline=False)
    return figure


def region_map(events):
    """Epicentres coloured and sized by magnitude band, inside the outline of the region box."""
    figure = go.Figure(go.Scattergeo(lat=[lat for lat, _ in BOX], lon=[lon for _, lon in BOX], mode="lines",
                                     line=dict(width=1, color=MUTED), hoverinfo="skip", showlegend=False))
    for band_key, band in BANDS.items():                 # one trace per band, so the legend lists them
        part = events[events["band_key"] == band_key]
        figure.add_trace(go.Scattergeo(
            lat=part["latitude"], lon=part["longitude"], mode="markers", name=band,
            marker=dict(size=BAND_SIZES[band_key], color=BAND_COLORS[band_key], opacity=0.8),
            customdata=part[["date", "magnitude", "mag_type", "depth_km", "town", "country_code",
                             "distance_to_town_km"]],
            hovertemplate="<b>Magnitude %{customdata[1]:.1f} (%{customdata[2]})</b><br>%{customdata[0]}, "
                          "depth %{customdata[3]:.0f} km<br>%{customdata[6]:.0f} km from %{customdata[4]} "
                          "(%{customdata[5]})<extra></extra>"))
    figure.update_geos(projection_type="mercator", lataxis_range=[31, 44], lonaxis_range=[24, 46], resolution=50,
                       showland=True, landcolor=LAND, showocean=True, oceancolor=SURFACE, showcountries=True,
                       countrycolor=AXIS, coastlinecolor=AXIS, showframe=False, bgcolor=SURFACE)
    return style(figure, 560)


def per_year_chart(counts):
    """Stacked bars per year: other earthquakes (blue) and aftershocks (orange)."""
    figure = go.Figure(go.Bar(x=counts.index, y=counts[0], name="Other earthquakes", marker_color=BLUE,
                              marker_line=dict(width=1, color=SURFACE),
                              hovertemplate="%{x}: %{y} other earthquakes<extra></extra>"))
    if counts[1].sum() > 0:                              # no orange series when there is no aftershock
        figure.add_trace(go.Bar(x=counts.index, y=counts[1], name="Aftershocks (rule R6)", marker_color=ORANGE,
                                marker_line=dict(width=1, color=SURFACE),
                                hovertemplate="%{x}: %{y} aftershocks<extra></extra>"))
    figure.update_layout(barmode="stack", bargap=0.35, barcornerradius=4, showlegend=len(figure.data) > 1)
    return style(figure, 340)


def top_towns_chart(events, n=10):
    """Ranked bars: the towns that are the nearest town (rule R3) of the most earthquakes."""
    top = events.groupby("town_key").agg(town=("town", "first"), country=("country_code", "first"),
                                         earthquakes=("event_id", "size")).nlargest(n, "earthquakes")
    names = top["town"] + " (" + top["country"] + ")"
    positions = list(range(len(top)))                    # by position, so two towns with one name stay apart
    figure = go.Figure(go.Bar(x=top["earthquakes"], y=positions, orientation="h", marker_color=BLUE,
                              text=top["earthquakes"], textposition="outside", cliponaxis=False,
                              customdata=names, hovertemplate="%{customdata}: nearest town of %{x} earthquakes"
                                                              "<extra></extra>"))
    figure.update_yaxes(tickvals=positions, ticktext=names, autorange="reversed", showgrid=False)
    figure.update_xaxes(showticklabels=False)
    figure.update_layout(bargap=0.4, barcornerradius=4)
    return style(figure, 340)


def lebanon_chart(counts):
    """Bars per year: earthquakes within 100 km of Lebanon (rule R5)."""
    figure = go.Figure(go.Bar(x=counts.index, y=counts[1], marker_color=BLUE,
                              hovertemplate="%{x}: %{y} earthquakes within 100 km<extra></extra>"))
    figure.update_layout(bargap=0.35, barcornerradius=4)
    return style(figure, 260)


def html_table(titles, rows, class_name):
    """A plain HTML table: a row of column titles, then one row per record."""
    header = html.Tr([html.Th(title) for title in titles])
    body = [html.Tr([html.Td(value) for value in row]) for row in rows]
    return html.Table([header] + body, className=class_name)


def table_view(counts):
    """The per-year numbers as a table, so no value is reachable only by hovering."""
    rows = [[year, row[0], row[1], row[0] + row[1]] for year, row in counts.iterrows()]
    return html_table(["Year", "Other earthquakes", "Aftershocks", "Total"], rows, "table-view")


def lebanon_row(event):
    """One row of the Lebanon table (same order as LEBANON_TITLES), numbers rounded for reading."""
    return [event.date, f"{event.magnitude:.1f}", event.mag_type, f"{event.depth_km:.0f}", event.lebanese_place,
            f"{event.distance_to_lebanon_km:.1f}", event.town]


# ------------------------------------------------------------------- layout
def tile(label, tile_id):
    """A KPI tile: a label, a big value and a caption; a callback fills the last two."""
    return html.Div([html.Div(label, className="tile-label"), html.Div(id=f"{tile_id}-value", className="tile-value"),
                     html.Div(id=f"{tile_id}-caption", className="tile-caption")], className="tile")


def card(title, *children):
    return html.Div([html.H3(title), *children], className="card")


def build_layout(first_year, last_year):
    filters = html.Div([
        html.Div([html.Div("Years", className="filter-label"),
                  dcc.RangeSlider(first_year, last_year, step=1, value=[first_year, last_year], id="years",
                                  marks={year: str(year) for year in range(first_year, last_year + 1, 5)},
                                  tooltip={"placement": "bottom"})], className="filter filter-years"),
        html.Div([html.Div("Magnitude band (rule R2)", className="filter-label"),
                  dcc.Checklist([{"label": band, "value": key} for key, band in BANDS.items()],
                                list(BANDS), id="bands", inline=True)], className="filter"),
        html.Div([html.Div("Aftershocks (rule R6)", className="filter-label"),
                  dcc.RadioItems([{"label": "Include", "value": "include"}, {"label": "Exclude", "value": "exclude"}],
                                 "include", id="aftershocks", inline=True)], className="filter"),
    ], className="filters")

    region = html.Section([
        html.H2("Region: 32 to 43 N, 25 to 45 E"),
        html.P("Earthquakes of magnitude 4 or more in the box around Lebanon, Cyprus and Turkey (rule R1). "
               "The box also covers parts of Greece, Syria, Iraq, Iran, Armenia and Georgia.",
               className="section-note"),
        html.Div([tile("Earthquakes", "region-count"), tile("Aftershocks among them", "region-aftershocks"),
                  tile("Strongest", "region-strongest")], className="tiles"),
        card("Where: epicentres by magnitude band (hover for the magnitude type and the nearest town)",
             dcc.Graph(id="region-map", config={"displaylogo": False})),
        html.Div([
            card("How often: earthquakes per year", dcc.Graph(id="region-years", config={"displayModeBar": False}),
                 html.Details([html.Summary("Show as a table"), html.Div(id="region-table")])),
            card("Which towns: the nearest town (rule R3) of the most earthquakes",
                 dcc.Graph(id="region-towns", config={"displayModeBar": False})),
        ], className="two-columns"),
    ])

    lebanon = html.Section([
        html.H2("Lebanon: earthquakes within 100 km of a Lebanese place"),
        html.P("Rule R5: the nearest populated place in GeoNames' Lebanese file (LB.zip, rule R4) is 100 km "
               "away or less.", className="section-note"),
        html.Div([tile("Within 100 km of Lebanon", "lebanon-count"), tile("Strongest", "lebanon-strongest"),
                  tile("Closest to a Lebanese place", "lebanon-closest")], className="tiles"),
        card("Earthquakes within 100 km of Lebanon per year",
             dcc.Graph(id="lebanon-years", config={"displayModeBar": False})),
        card("The earthquakes and their nearest Lebanese place, latest first", html.Div(id="lebanon-table")),
    ])

    footer = html.Footer([
        html.P("Magnitudes are compared as published by USGS. Their types differ (mb, mwr, mww, ...): a 4.2 mb "
               "is not the same measurement as a 4.2 mww, so the type is shown with every magnitude."),
        html.P("Aftershocks (rule R6): below magnitude 7.0, at most 30 days after and 100 km from an earthquake "
               "of 7.0 or more. All the rules: docs/business_rules.md."),
        html.P("Sources: USGS earthquake catalogue (public domain); GeoNames cities1000 and LB (CC BY 4.0, "
               "geonames.org). Times and dates are UTC."),
    ])

    header = html.Header([
        html.H1("Earthquakes around Lebanon, Cyprus and Turkey"),
        html.P("From 2000 to 2025, how often did earthquakes of magnitude 4 or more strike the region, where were "
               "they concentrated, and which towns were closest to them, especially in Lebanon?",
               className="question"),
    ])
    return html.Div([header, filters, region, lebanon, footer], className="page")


# ------------------------------------------------------------------ the app
if not WAREHOUSE.exists():
    sys.exit(f"No warehouse at {WAREHOUSE}: run  python run_pipeline.py  first.")

BANDS = dict(read_warehouse("SELECT band_key, band FROM dim_magnitude_band ORDER BY band_key").values.tolist())
YEARS = read_warehouse("SELECT MIN(year) AS first, MAX(year) AS last FROM dim_date").iloc[0]
app = Dash(__name__, title="Earthquakes around Lebanon")
app.layout = build_layout(int(YEARS["first"]), int(YEARS["last"]))
FILTERS = [Input("years", "value"), Input("bands", "value"), Input("aftershocks", "value")]


@app.callback(Output("region-count-value", "children"), Output("region-count-caption", "children"),
              Output("region-aftershocks-value", "children"), Output("region-aftershocks-caption", "children"),
              Output("region-strongest-value", "children"), Output("region-strongest-caption", "children"),
              Output("region-map", "figure"), Output("region-years", "figure"), Output("region-table", "children"),
              Output("region-towns", "figure"), *FILTERS)
def update_region(years, bands, aftershocks):
    """Everything in the region section, for the filters chosen."""
    events = filter_events(years, bands, aftershocks)
    counts = per_year_counts(events, years, "is_aftershock")

    if aftershocks == "exclude":
        share = "excluded by the filter"
    elif events.empty:
        share = ""
    else:
        share = f"{events['is_aftershock'].mean():.0%} of the earthquakes shown"

    if events.empty:
        strongest_value, strongest_caption = "none", "no earthquake matches the filters"
    else:
        strongest = events.loc[events["magnitude"].idxmax()]
        strongest_value = f"{strongest['magnitude']:.1f}"
        strongest_caption = (f"{strongest['mag_type']}, {strongest['date']}, "
                             f"near {strongest['town']} ({strongest['country_code']})")

    return (f"{len(events):,}", f"{years[0]} to {years[1]}", f"{int(events['is_aftershock'].sum()):,}", share,
            strongest_value, strongest_caption, region_map(events), per_year_chart(counts),
            table_view(counts), top_towns_chart(events))


@app.callback(Output("lebanon-count-value", "children"), Output("lebanon-count-caption", "children"),
              Output("lebanon-strongest-value", "children"), Output("lebanon-strongest-caption", "children"),
              Output("lebanon-closest-value", "children"), Output("lebanon-closest-caption", "children"),
              Output("lebanon-years", "figure"), Output("lebanon-table", "children"), *FILTERS)
def update_lebanon(years, bands, aftershocks):
    """Everything in the Lebanon section: only the earthquakes within 100 km (rule R5)."""
    events = filter_events(years, bands, aftershocks)
    near = events[events["near_lebanon"] == 1]
    counts = per_year_counts(events, years, "near_lebanon")

    if near.empty:
        strongest_value, strongest_caption = "none", "no earthquake within 100 km matches the filters"
        closest_value, closest_caption = "none", ""
    else:
        strongest = near.loc[near["magnitude"].idxmax()]
        strongest_value = f"{strongest['magnitude']:.1f}"
        strongest_caption = (f"{strongest['mag_type']}, {strongest['date']}, "
                             f"{strongest['distance_to_lebanon_km']:.0f} km from {strongest['lebanese_place']}")
        closest = near.loc[near["distance_to_lebanon_km"].idxmin()]
        closest_value = f"{closest['distance_to_lebanon_km']:.1f} km"
        closest_caption = (f"magnitude {closest['magnitude']:.1f} ({closest['mag_type']}), {closest['date']}, "
                           f"from {closest['lebanese_place']}")

    rows = [lebanon_row(event) for event in near.sort_values("time_utc", ascending=False).itertuples()]
    table = html_table(LEBANON_TITLES, rows, "events-table")
    return (f"{len(near):,}", f"{years[0]} to {years[1]}", strongest_value, strongest_caption,
            closest_value, closest_caption, lebanon_chart(counts), table)


if __name__ == "__main__":
    app.run(debug=False)          # http://127.0.0.1:8050
