"""
Chart helpers (Altair, comes with Streamlit).
Style: soft gradient areas, rounded bars, one y-axis per chart, quiet grid,
hover tooltips, a legend whenever there is more than one series.
Series colors (teal, lime, lavender, rose — on a white card) were checked for color-blind safety.
"""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from utils.i18n import t
from utils.ui import GRID, INDIGO, INK, INK_2, ORANGE, ROSE, TEAL

FONT = "Cairo, 'Segoe UI', sans-serif"
CARD, RULE = "#FFFFFF", "#C3D1CB"   # white card behind the charts, guide lines


def _style(chart: alt.Chart, height: int = 260) -> alt.Chart:
    return (
        chart.properties(height=height)
        .configure(font=FONT, background="transparent")
        .configure_view(strokeWidth=0)
        .configure_axis(labelColor=INK_2, titleColor=INK_2, gridColor=GRID, gridDash=[3, 4], domain=False,
                        ticks=False, labelFontSize=11, titleFontSize=11, titleFontWeight="normal", labelPadding=8)
        .configure_legend(orient="top", labelColor=INK, title=None, labelFontSize=12, symbolType="circle", symbolSize=90)
    )


def show(chart: alt.Chart, height: int = 260) -> None:
    st.altair_chart(_style(chart, height), width="stretch", theme=None)


def line_chart(df: pd.DataFrame, x: str, y: str, y_title: str, color: str = INDIGO, x_format: str = "%d %b") -> alt.Chart:
    """Single-series line with a soft gradient area and a hover crosshair."""
    hover = alt.selection_point(fields=[x], nearest=True, on="pointerover", empty=False)
    base = alt.Chart(df[[x, y]].reset_index(drop=True)).encode(
        x=alt.X(f"{x}:T", title=None, axis=alt.Axis(format=x_format, tickCount=6, grid=False)),
        y=alt.Y(f"{y}:Q", title=y_title, scale=alt.Scale(zero=False)),
    )
    area = base.mark_area(
        interpolate="monotone",
        color=alt.Gradient(gradient="linear", x1=1, x2=1, y1=1, y2=0,
                           stops=[alt.GradientStop(color=CARD, offset=0), alt.GradientStop(color=color, offset=1)]),
        opacity=.3,
    )
    line = base.mark_line(color=color, strokeWidth=2.5, interpolate="monotone")
    # invisible points catch the mouse; the nearest one is shown with a guide line + tooltip
    catcher = base.mark_point(size=400, opacity=0).add_params(hover)
    rule = base.mark_rule(color=RULE, strokeDash=[4, 4]).encode(
        tooltip=[alt.Tooltip(f"{x}:T", title=t("Date"), format="%a %d %b %Y"), alt.Tooltip(f"{y}:Q", title=y_title, format=",")],
    ).transform_filter(hover)
    dot = base.mark_point(color=color, filled=True, size=90, stroke=CARD, strokeWidth=2.5, opacity=1).transform_filter(hover)
    return alt.layer(area, line, catcher, rule, dot)


def stacked_bars(df: pd.DataFrame, x: str, series: dict[str, str], y_title: str, x_format: str = "%d %b") -> alt.Chart:
    """Stacked bars, e.g. Reels / Posts / Stories views per day.
    `series` maps column -> display name (max 3 series, fixed colors)."""
    long = df.melt(id_vars=[x], value_vars=list(series), var_name="series", value_name="value")
    long["series"] = long["series"].map(series)
    order = list(series.values())
    return alt.Chart(long).mark_bar(stroke=CARD, strokeWidth=1.5, cornerRadius=3).encode(
        x=alt.X(f"{x}:T", title=None, axis=alt.Axis(format=x_format, tickCount=6, grid=False)),
        y=alt.Y("value:Q", title=y_title, stack="zero"),
        color=alt.Color("series:N", scale=alt.Scale(domain=order, range=[INDIGO, ORANGE, TEAL][: len(order)]), sort=order),
        order=alt.Order("series_order:Q"),
        tooltip=[alt.Tooltip(f"{x}:T", title=t("Date"), format="%d %b %Y"), alt.Tooltip("series:N", title=t("Type")),
                 alt.Tooltip("value:Q", title=y_title, format=",")],
    ).transform_calculate(series_order=f"indexof({order}, datum.series)")


def type_bars(df: pd.DataFrame, value: str, value_title: str) -> alt.Chart:
    """One horizontal bar per content type (Reels / Posts / Stories, fixed order and colors), value written at the end.
    df: label, value column, text (the written value), tip_posts / tip_total / tip_avg (for the tooltip)."""
    order = list(df["label"])
    base = alt.Chart(df).encode(
        y=alt.Y("label:N", sort=order, title=None, axis=alt.Axis(labelFontSize=12, labelColor=INK, labelPadding=10)),
        x=alt.X(f"{value}:Q", title=value_title, axis=alt.Axis(format="~s", tickCount=4), scale=alt.Scale(zero=True)),
        tooltip=[alt.Tooltip("label:N", title=t("Type")), alt.Tooltip("tip_posts:N", title=t("Posts in the period")),
                 alt.Tooltip("tip_total:N", title=t("Total views")), alt.Tooltip("tip_avg:N", title=t("Average views per post"))],
    )
    bars = base.mark_bar(cornerRadiusEnd=4, height={"band": 0.55}).encode(
        color=alt.Color("label:N", scale=alt.Scale(domain=order, range=[INDIGO, ORANGE, TEAL][: len(order)]), legend=None))
    labels = base.mark_text(align="left", dx=6, color=INK, fontSize=12, fontWeight=600).encode(text="text:N")
    return alt.layer(bars, labels)


def gain_loss_bars(df: pd.DataFrame, x: str, gain: str, loss: str, x_format: str = "%d %b") -> alt.Chart:
    """New followers above zero, unfollows below zero."""
    new, lost = t("New followers"), t("Unfollows")
    long = pd.DataFrame({
        x: list(df[x]) * 2,
        "value": list(df[gain]) + [-v for v in df[loss]],
        "series": [new] * len(df) + [lost] * len(df),
    })
    bars = alt.Chart(long).mark_bar(cornerRadius=3).encode(
        x=alt.X(f"{x}:T", title=None, axis=alt.Axis(format=x_format, tickCount=6, grid=False)),
        y=alt.Y("value:Q", title=t("Followers")),
        color=alt.Color("series:N", scale=alt.Scale(domain=[new, lost], range=[INDIGO, ROSE])),
        tooltip=[alt.Tooltip(f"{x}:T", title=t("Date"), format="%d %b %Y"), alt.Tooltip("series:N", title=" "),
                 alt.Tooltip("value:Q", title=t("Followers"), format="+,")],
    )
    zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color=RULE).encode(y="y:Q")
    return alt.layer(bars, zero)


def hbar(df: pd.DataFrame, category: str, value: str, value_title: str, color: str = INDIGO) -> alt.Chart:
    """Horizontal bars sorted by value (e.g. items per category)."""
    bars = alt.Chart(df).mark_bar(color=color, cornerRadiusEnd=6, height={"band": 0.6}).encode(
        y=alt.Y(f"{category}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=160)),
        x=alt.X(f"{value}:Q", title=value_title, axis=alt.Axis(tickMinStep=1)),
        tooltip=[alt.Tooltip(f"{category}:N", title=t("Category")), alt.Tooltip(f"{value}:Q", title=value_title)],
    )
    labels = bars.mark_text(align="left", dx=4, color=INK_2, fontSize=11).encode(text=f"{value}:Q")
    return alt.layer(bars, labels)


def donut(values: dict[str, float], total_label: str = "") -> alt.Chart:
    """Ring chart (e.g. content by status) with the total in the middle.
    Colors follow the order of `values`: orange, teal, indigo, rose."""
    df = pd.DataFrame({"name": list(values), "value": list(values.values())})
    domain = list(values)
    ring = alt.Chart(df).mark_arc(innerRadius=52, outerRadius=78, cornerRadius=4, padAngle=0.03).encode(
        theta=alt.Theta("value:Q", stack=True),
        color=alt.Color("name:N", scale=alt.Scale(domain=domain, range=[ORANGE, TEAL, INDIGO, ROSE][: len(domain)]), legend=None),
        order=alt.Order("order:Q"),
        tooltip=[alt.Tooltip("name:N", title=t("Status")), alt.Tooltip("value:Q", title=total_label or " ")],
    ).transform_calculate(order=f"indexof({domain}, datum.name)")
    total = int(sum(values.values()))
    big = alt.Chart(pd.DataFrame({"v": [f"{total}"]})).mark_text(fontSize=26, fontWeight=800, color=INK, dy=-6).encode(text="v:N")
    small = alt.Chart(pd.DataFrame({"v": [total_label]})).mark_text(fontSize=11, color=INK_2, dy=16).encode(text="v:N")
    return alt.layer(ring, big, small)
