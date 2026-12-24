"""Zippto Night Owl dashboard.

Reads the cleaned, aggregated outputs committed in outputs/dashboard/, so the
deployed app needs neither the 37 MB raw file nor a database. Rebuild those
outputs with `python -m zippto.pipeline --download`.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).parent
DATA = ROOT / "outputs" / "dashboard"

sys.path.insert(0, str(ROOT / "src"))
from zippto.ask import render_ask_tab  # noqa: E402  (path is set above for Streamlit Cloud)

LAUNCH = pd.Timestamp("2026-09-28 00:00:00")
NIGHT_COLOR = "#1f3b73"
DAY_COLOR = "#f2a541"
ACCENT = "#c0392b"

st.set_page_config(page_title="Zippto Night Owl", page_icon="\U0001F319", layout="wide")


@st.cache_data(show_spinner=False)
def load_orders() -> pd.DataFrame:
    df = pd.read_csv(DATA / "orders.csv.gz", parse_dates=["ts_ist"])
    df["is_night"] = df["is_night"].astype(bool)
    df["on_time"] = df["on_time"].astype(bool)
    df["since_launch"] = df["since_launch"].astype(bool)
    return df


@st.cache_data(show_spinner=False)
def load_csv(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA / name)


@st.cache_data(show_spinner=False)
def load_costs() -> dict:
    return dict(zip(load_csv("costs.csv")["metric"], load_csv("costs.csv")["value"]))


orders = load_orders()
costs = load_costs()
answers = load_csv("answers.csv")
exp_summary = load_csv("experiment_summary.csv")
exp_week = load_csv("experiment_week.csv")

delivered_all = orders[orders["status"] == "DELIVERED"]
store_per_night_order = (
    costs["night_store_cost_total"] / delivered_all[delivered_all["is_night"]].shape[0]
)

# ------------------------------------------------------------------ sidebar
st.sidebar.title("Filters")
cities = sorted(orders["city"].unique())
sel_cities = st.sidebar.multiselect("City", cities, default=cities)

bands = ["00-03 night", "06-09", "10-13", "14-17", "18-21", "22-23"]
sel_bands = st.sidebar.multiselect("Hour band (IST)", bands, default=bands)

weeks = sorted(int(w) for w in orders["week"].dropna().unique())
sel_weeks = st.sidebar.slider("Week (1 = week of 3 Aug 2026)", min(weeks), max(weeks), (min(weeks), max(weeks)))

group = st.sidebar.radio("Experiment group", ["All", "free_delivery", "control"], horizontal=False)

since_launch_only = st.sidebar.checkbox("Since launch only (28 Sep 2026)", value=False)
st.sidebar.caption(
    "Night = 00:00-04:00 IST. Contribution margin is net revenue (22% of GMV less "
    "discount, plus delivery fee) less rider, packaging and night store cost."
)

mask = (
    orders["city"].isin(sel_cities)
    & orders["hour_band"].isin(sel_bands)
    & orders["week"].between(sel_weeks[0], sel_weeks[1])
)
if group != "All":
    mask &= orders["experiment_group"].eq(group)
if since_launch_only:
    mask &= orders["since_launch"]
view = orders[mask]


def metrics(frame: pd.DataFrame) -> dict:
    """Headline numbers for any filtered slice."""
    deliv = frame[frame["status"] == "DELIVERED"]
    refunds = frame[frame["status"] == "REFUNDED"]
    if deliv.empty:
        return {}
    night = deliv[deliv["is_night"]]
    gross = deliv["gmv"].sum()
    refunded = -refunds["gmv"].sum()
    cm_excl = deliv["contribution_before_store"].sum()
    cm_incl = cm_excl - store_per_night_order * len(night)
    night_customers = night.groupby("customer_id").size()
    return {
        "orders": len(deliv),
        "gross_gmv": gross,
        "net_gmv": gross - refunded,
        "aov": gross / len(deliv),
        "on_time": deliv["on_time"].mean() * 100,
        "cm_excl": cm_excl / len(deliv),
        "cm_incl": cm_incl / len(deliv),
        "night_share": len(night) / len(deliv) * 100,
        "repeat": (night_customers >= 2).mean() * 100 if len(night_customers) else np.nan,
        "refund_rate": refunded / gross * 100 if gross else np.nan,
        "night_orders": len(night),
    }


m = metrics(view)

# ------------------------------------------------------------------- header
st.title("Zippto Night Owl")
st.caption(
    f"{m.get('orders', 0):,} delivered orders in view \u00b7 "
    f"weeks {sel_weeks[0]}-{sel_weeks[1]} \u00b7 "
    f"{'since launch' if since_launch_only else 'all 16 weeks'} \u00b7 "
    f"group: {group}"
)

if not m:
    st.warning("No orders match these filters.")
    st.stop()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Delivered orders", f"{m['orders']:,}")
c2.metric("Net GMV", f"\u20b9{m['net_gmv'] / 1e7:,.2f} Cr")
c3.metric("AOV", f"\u20b9{m['aov']:,.0f}")
c4.metric("On-time", f"{m['on_time']:.1f}%")

c5, c6, c7, c8 = st.columns(4)
c5.metric("CM / order (before store cost)", f"\u20b9{m['cm_excl']:,.2f}")
if since_launch_only:
    c6.metric(
        "CM / order (with night store cost)",
        f"\u20b9{m['cm_incl']:,.2f}",
        help=f"Night orders carry \u20b9{store_per_night_order:,.2f} of the fixed night store bill each.",
    )
else:
    c6.metric(
        "CM / order (with night store cost)",
        "n/a",
        help="The night store bill only exists from launch, so this figure is shown on the "
        "since-launch view. Before launch there were no night stores to pay for.",
    )
c7.metric("Night share", f"{m['night_share']:.1f}%")
c8.metric("Night repeat rate", "n/a" if np.isnan(m["repeat"]) else f"{m['repeat']:.1f}%")

tab_overview, tab_city, tab_hours, tab_experiment, tab_answers, tab_ask = st.tabs(
    ["Overview", "City", "Hours", "Experiment", "Answers", "Ask the data"]
)

# ----------------------------------------------------------------- overview
with tab_overview:
    left, right = st.columns(2)
    seg = (
        view[view["status"] == "DELIVERED"]
        .assign(segment=lambda d: np.where(d["is_night"], "Night 00-04", "Day"))
        .groupby("segment")
        .agg(
            orders=("order_id", "size"),
            aov=("gmv", "mean"),
            on_time=("on_time", "mean"),
            cm=("contribution_before_store", "mean"),
        )
        .reset_index()
    )
    seg["on_time"] *= 100

    with left:
        fig = px.bar(
            seg, x="segment", y="cm", color="segment", text_auto=".0f",
            color_discrete_sequence=[NIGHT_COLOR, DAY_COLOR],
            title="Contribution per order before night store cost (\u20b9)",
        )
        fig.update_layout(showlegend=False, height=320, margin=dict(t=50, b=10))
        st.plotly_chart(fig, width="stretch")
    with right:
        fig = px.bar(
            seg, x="segment", y="orders", color="segment", text_auto=",",
            color_discrete_sequence=[NIGHT_COLOR, DAY_COLOR],
            title="Delivered orders",
        )
        fig.update_layout(showlegend=False, height=320, margin=dict(t=50, b=10))
        st.plotly_chart(fig, width="stretch")

    weekly = (
        view[view["status"] == "DELIVERED"]
        .groupby("week")
        .agg(orders=("order_id", "size"), night=("is_night", "sum"))
        .reset_index()
    )
    weekly["night_share"] = weekly["night"] / weekly["orders"] * 100
    fig = go.Figure()
    fig.add_bar(x=weekly["week"], y=weekly["orders"], name="All orders", marker_color="#d9d9d9")
    fig.add_bar(x=weekly["week"], y=weekly["night"], name="Night orders", marker_color=NIGHT_COLOR)
    fig.add_trace(
        go.Scatter(
            x=weekly["week"], y=weekly["night_share"], name="Night share %",
            yaxis="y2", mode="lines+markers", line=dict(color=ACCENT, width=3),
        )
    )
    fig.update_layout(
        title="Orders and night share by week (night launched in week 9)",
        barmode="overlay",
        yaxis=dict(title="Orders"),
        yaxis2=dict(title="Night share %", overlaying="y", side="right", range=[0, 25]),
        height=380,
        margin=dict(t=50, b=10),
        legend=dict(orientation="h", y=1.12),
    )
    st.plotly_chart(fig, width="stretch")

    st.dataframe(
        seg.rename(
            columns={"orders": "Orders", "aov": "AOV (\u20b9)", "on_time": "On-time %", "cm": "CM / order (\u20b9)"}
        ).round(2),
        width="stretch",
        hide_index=True,
    )

# --------------------------------------------------------------------- city
with tab_city:
    city = (
        view[view["status"] == "DELIVERED"]
        .groupby("city")
        .agg(
            orders=("order_id", "size"),
            gmv=("gmv", "sum"),
            aov=("gmv", "mean"),
            on_time=("on_time", "mean"),
            cm=("contribution_before_store", "mean"),
            night_orders=("is_night", "sum"),
        )
        .reset_index()
    )
    night_city = (
        view[(view["status"] == "DELIVERED") & view["is_night"]]
        .groupby("city")
        .agg(night_cm=("contribution_before_store", "mean"), night_aov=("gmv", "mean"))
        .reset_index()
    )
    city = city.merge(night_city, on="city", how="left")
    city["night_cm_with_store"] = city["night_cm"] - store_per_night_order
    city = city.sort_values("night_cm_with_store")

    left, right = st.columns(2)
    with left:
        fig = px.bar(
            city, x="night_cm_with_store", y="city", orientation="h",
            title="Night contribution per order, store cost included (\u20b9)",
            color=city["night_cm_with_store"] > 0,
            color_discrete_map={True: "#2e7d32", False: ACCENT}, text_auto=".1f",
        )
        fig.update_layout(showlegend=False, height=340, margin=dict(t=50, b=10))
        st.plotly_chart(fig, width="stretch")
    with right:
        net = (
            view.groupby("city")["gmv"].sum().sort_values()
        ).reset_index()
        fig = px.bar(net, x="gmv", y="city", orientation="h",
                     title="Net GMV in view (\u20b9)", text_auto=".3s")
        fig.update_traces(marker_color="#4a6fa5")
        fig.update_layout(height=340, margin=dict(t=50, b=10))
        st.plotly_chart(fig, width="stretch")

    st.subheader("Drill down")
    picked = st.selectbox("City", sorted(city["city"].unique()))
    detail = (
        view[(view["status"] == "DELIVERED") & (view["city"] == picked)]
        .groupby(["week", "hour_band"])
        .agg(
            orders=("order_id", "size"),
            gmv=("gmv", "sum"),
            aov=("gmv", "mean"),
            on_time=("on_time", "mean"),
            cm=("contribution_before_store", "mean"),
        )
        .reset_index()
    )
    detail["on_time"] *= 100
    st.caption(f"{picked}: {len(detail):,} week/hour combinations in view")
    st.dataframe(
        detail.round(2).rename(
            columns={"orders": "Orders", "gmv": "GMV (\u20b9)", "aov": "AOV (\u20b9)",
                     "on_time": "On-time %", "cm": "CM / order (\u20b9)"}
        ),
        width="stretch",
        hide_index=True,
        height=320,
    )

# -------------------------------------------------------------------- hours
with tab_hours:
    hours = (
        view[view["status"] == "DELIVERED"]
        .groupby(["hour_band", "is_night"])
        .agg(
            orders=("order_id", "size"),
            aov=("gmv", "mean"),
            cm=("contribution_before_store", "mean"),
            on_time=("on_time", "mean"),
            rider=("rider_cost", "mean"),
        )
        .reset_index()
    )
    hours["segment"] = np.where(hours["is_night"], "night", "day")
    hours["on_time"] *= 100
    order_bands = ["00-03 night", "06-09", "10-13", "14-17", "18-21", "22-23"]
    hours["hour_band"] = pd.Categorical(hours["hour_band"], order_bands, ordered=True)
    hours = hours.sort_values("hour_band")

    left, right = st.columns(2)
    with left:
        fig = px.bar(
            hours, x="hour_band", y="cm", color="segment",
            color_discrete_sequence=[NIGHT_COLOR, DAY_COLOR],
            title="Contribution per order by hour band (\u20b9)",
        )
        fig.update_layout(height=340, margin=dict(t=50, b=10), xaxis_title=None)
        st.plotly_chart(fig, width="stretch")
    with right:
        fig = px.bar(
            hours, x="hour_band", y="orders", color="segment",
            color_discrete_sequence=[NIGHT_COLOR, DAY_COLOR],
            title="Orders by hour band",
        )
        fig.update_layout(height=340, margin=dict(t=50, b=10), xaxis_title=None)
        st.plotly_chart(fig, width="stretch")

    st.caption(
        "There are no orders at all between 04:00 and 05:59 IST in this dataset: the night "
        "window ends exactly where the night operation ends, and day trading starts at 06:00."
    )
    st.dataframe(
        hours[["hour_band", "segment", "orders", "aov", "rider", "cm", "on_time"]]
        .round(2)
        .rename(columns={"hour_band": "Hour band", "segment": "Segment", "orders": "Orders",
                         "aov": "AOV (\u20b9)", "rider": "Rider cost / order (\u20b9)",
                         "cm": "CM / order (\u20b9)", "on_time": "On-time %"}),
        width="stretch", hide_index=True,
    )

# --------------------------------------------------------------- experiment
with tab_experiment:
    st.markdown(
        "Free delivery at night against control. The table below is computed on the full "
        "since-launch sample, because a filtered slice would break the randomisation; the "
        "charts underneath follow the sidebar filters."
    )
    show = exp_summary.copy()
    show["95% CI"] = show.apply(lambda r: f"{r['ci_low']:,.4f} to {r['ci_high']:,.4f}", axis=1)
    st.dataframe(
        show[["metric", "free_delivery", "control", "difference", "95% CI",
              "relative_lift_pct", "p_value"]].round(4),
        width="stretch", hide_index=True,
    )

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=exp_week["week"], y=exp_week["lift"] * 100, mode="lines+markers",
        name="Lift", line=dict(color=ACCENT, width=3),
    ))
    fig.add_trace(go.Scatter(
        x=pd.concat([exp_week["week"], exp_week["week"][::-1]]),
        y=pd.concat([exp_week["lift_ci_high"] * 100, exp_week["lift_ci_low"][::-1] * 100]),
        fill="toself", fillcolor="rgba(192,57,43,0.15)", line=dict(color="rgba(0,0,0,0)"),
        name="95% CI", showlegend=True,
    ))
    fig.update_layout(
        title="Night orders per user: free delivery lift over control, week by week",
        xaxis_title="Week", yaxis_title="Lift (%)", height=380, margin=dict(t=50, b=10),
    )
    st.plotly_chart(fig, width="stretch")
    st.caption(
        "The lift falls from 37% in launch week to roughly nothing by week 16, which is what a "
        "novelty effect looks like. The waiver also cuts contribution per night order by about "
        "\u20b925, so the offer needs far more volume than it created to pay for itself."
    )

    grp = (
        view[view["status"] == "DELIVERED"]
        .groupby("experiment_group")
        .agg(orders=("order_id", "size"), aov=("gmv", "mean"),
             cm=("contribution_before_store", "mean"), on_time=("on_time", "mean"))
        .reset_index()
    )
    if not grp.empty:
        grp["on_time"] *= 100
        st.dataframe(
            grp.round(2).rename(columns={"experiment_group": "Group", "orders": "Orders",
                                         "aov": "AOV (\u20b9)", "cm": "CM / order (\u20b9)",
                                         "on_time": "On-time %"}),
            width="stretch", hide_index=True,
        )

# ------------------------------------------------------------------ answers
with tab_answers:
    st.markdown(
        "All twelve answers, each with the query that produced it, are in "
        "[ANSWERS.md](https://github.com/voletivinay532-cell/zippto-night-owl-analysis/blob/main/ANSWERS.md). "
        "The table below is the same list."
    )
    st.dataframe(
        answers.rename(columns={"qid": "#", "question": "Question", "answer": "Answer"}),
        width="stretch", hide_index=True,
    )

# -------------------------------------------------------------- ask the data
with tab_ask:
    render_ask_tab(orders, costs, exp_summary)

st.divider()
st.caption(
    "Data: Zippto Night Owl v1.1, 340,249 raw orders over 16 weeks from 3 August 2026. "
    "Cleaning decisions and before/after counts are in DATA_QUALITY.md; the margin ladder is in "
    "UNIT_ECONOMICS.md; the experiment readout is in EXPERIMENT.md."
)
