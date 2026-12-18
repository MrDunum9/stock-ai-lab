"""Vega-Lite views used by the local dashboard."""

import altair as alt
import pandas as pd

PALETTE = ["#087967", "#EA894D", "#4063AF", "#874F87", "#849DA8", "#B29C44"]


def finish(chart, height=255):
    return (
        chart.properties(height=height)
        .configure_view(stroke=None)
        .configure_axis(
            domain=False,
            gridColor="#EDF1F2",
            tickSize=0,
            labelPadding=9,
            labelColor="#546976",
            titleColor="#546976",
            labelFontSize=12,
        )
        .configure_legend(
            title=None,
            orient="top",
            labelFontSize=12,
            symbolStrokeWidth=3,
            labelColor="#223D4D",
            padding=2,
        )
    )


def lines(values: pd.DataFrame, label: str):
    long = (
        values.rename_axis("date").reset_index().melt("date", var_name="series", value_name="value")
    )
    path = (
        alt.Chart(long)
        .mark_line(strokeWidth=2, clip=True)
        .encode(
            x=alt.X("date:T", title=None, axis=alt.Axis(format="%Y-%m", tickCount=6, grid=False)),
            y=alt.Y("value:Q", title=None, scale=alt.Scale(zero=False)),
            color=alt.Color("series:N", scale=alt.Scale(range=PALETTE), sort=list(values.columns)),
            tooltip=[
                alt.Tooltip("date:T", title="日期", format="%Y-%m-%d"),
                alt.Tooltip("series:N", title="序列"),
                alt.Tooltip("value:Q", title=label, format=".3f"),
            ],
        )
    )
    return finish(path)


def candles(bars: pd.DataFrame):
    data = bars.tail(90).reset_index()
    data["day"] = data.date.dt.strftime("%Y-%m-%d")
    source = alt.Chart(data).encode(
        x=alt.X("day:O", title=None, axis=alt.Axis(values=list(data.day.iloc[::16]), labelAngle=0)),
        color=alt.condition(
            "datum.close >= datum.open", alt.value("#D87550"), alt.value("#087967")
        ),
        tooltip=["day", "open", "high", "low", "close", "volume"],
    )
    scale = alt.Scale(zero=False)
    wicks = source.mark_rule().encode(y=alt.Y("low:Q", title=None, scale=scale), y2="high:Q")
    bodies = source.mark_bar().encode(y=alt.Y("open:Q", title=None, scale=scale), y2="close:Q")
    return finish(wicks + bodies)


def costs(summary):
    data = summary.copy()
    data["cost"] = data.bps.astype(str) + " bp"
    bars = (
        alt.Chart(data)
        .mark_bar(cornerRadius=2)
        .encode(
            y=alt.Y(
                "rule:N", title=None, sort=list(data.rule.unique()), axis=alt.Axis(labelLimit=150)
            ),
            yOffset="cost:N",
            x=alt.X("mean_return:Q", title=None, axis=alt.Axis(format=".0%", tickCount=6)),
            color=alt.Color("cost:N", scale=alt.Scale(range=["#087967", "#B5CACF"])),
            tooltip=[
                alt.Tooltip("rule:N", title="规则"),
                alt.Tooltip("cost:N", title="单边成本"),
                alt.Tooltip("mean_return:Q", title="平均收益", format=".2%"),
            ],
        )
    )
    baseline = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color="#7C949F").encode(x="x:Q")
    return finish(bars + baseline)
