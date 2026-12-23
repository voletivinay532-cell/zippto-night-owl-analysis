"""The twelve business questions.

Each question is one function that takes the cleaned data and returns an
``Answer``: the number, the pandas expression that produced it, and any table
the dashboard or the written analysis needs. The ``query`` string on each
answer is the code that actually ran, kept next to it so the answer table in
ANSWERS.md can never drift from the numbers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from .cleaning import CleanData


@dataclass
class Answer:
    qid: int
    question: str
    answer: str
    value: Any
    query: str
    notes: str = ""
    table: pd.DataFrame | None = field(default=None)


# --------------------------------------------------------------- formatting
def inr(x: float, dp: int = 2) -> str:
    """Rupees, with the sign in front of the symbol."""
    return f"-\u20b9{abs(x):,.{dp}f}" if x < 0 else f"\u20b9{x:,.{dp}f}"


def pct(x: float, dp: int = 2) -> str:
    return f"{x:.{dp}f}%"


def since_launch_delivered(c: CleanData) -> pd.DataFrame:
    return c.delivered[c.delivered["since_launch"]]


def refunds_since_launch(c: CleanData) -> pd.DataFrame:
    """Refund rows whose *original order* was placed since launch."""
    return c.refunds[c.refunds["base_since_launch"].astype(bool)]


# ------------------------------------------------------------------ Q1 .. Q12
def q1_delivered_orders(c: CleanData) -> Answer:
    n = len(c.delivered)
    return Answer(
        qid=1,
        question="How many delivered orders are there after cleaning (all 16 weeks)?",
        answer=f"{n:,} delivered orders",
        value=n,
        query=(
            "orders = drop_duplicates(raw, 'order_id')\n"
            "orders = orders[orders.is_test == False]\n"
            "delivered = orders[orders.status == 'DELIVERED']\n"
            "len(delivered)"
        ),
        notes=(
            f"From {c.stats.raw_rows:,} raw rows: {c.stats.duplicate_rows_removed:,} duplicate "
            f"rows removed, {c.stats.test_rows_removed:,} test orders dropped, "
            f"{c.stats.cancelled_orders:,} cancelled and {c.stats.refund_rows:,} refund rows "
            "excluded from the delivered base."
        ),
    )


def q2_net_gmv_by_city(c: CleanData) -> Answer:
    d = since_launch_delivered(c)
    r = refunds_since_launch(c)
    gross = d.groupby("city")["gmv"].sum()
    refunds = (-r.groupby("base_city")["gmv"].sum()).reindex(gross.index).fillna(0.0)
    table = pd.DataFrame({"gmv": gross, "refunds": refunds})
    table["net_gmv"] = table["gmv"] - table["refunds"]
    table["orders"] = d.groupby("city").size().reindex(gross.index)
    table = table.sort_values("net_gmv", ascending=False)
    ranked = " > ".join(f"{city} {inr(v)}" for city, v in table["net_gmv"].items())
    return Answer(
        qid=2,
        question="What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.",
        answer=ranked,
        value={k: round(float(v), 2) for k, v in table["net_gmv"].items()},
        query=(
            "d = delivered[delivered.since_launch]\n"
            "gross  = d.groupby('city').gmv.sum()\n"
            "refund = -refunds[refunds.base_since_launch].groupby('base_city').gmv.sum()\n"
            "(gross - refund).sort_values(ascending=False)"
        ),
        notes=(
            "Refunds are separate negative rows; each one is attributed to the city of the "
            "order it refunds, not to the city field on the refund row."
        ),
        table=table.reset_index().rename(columns={"index": "city"}),
    )


def q3_night_share(c: CleanData) -> Answer:
    d = since_launch_delivered(c)
    share = d["is_night"].mean() * 100
    night = int(d["is_night"].sum())
    return Answer(
        qid=3,
        question="What share of orders since launch are night orders (%)?",
        answer=f"{pct(share)} ({night:,} of {len(d):,} delivered orders since launch)",
        value=round(float(share), 4),
        query=(
            "d = delivered[delivered.since_launch]\n"
            "d.is_night.mean() * 100   # night = 00:00-04:00 IST"
        ),
    )


def q4_aov(c: CleanData) -> Answer:
    d = since_launch_delivered(c)
    night = d[d["is_night"]]["gmv"]
    day = d[~d["is_night"]]["gmv"]
    return Answer(
        qid=4,
        question="What is the average order value (GMV) of night orders and of day orders since launch?",
        answer=f"Night {inr(night.mean())} \u00b7 Day {inr(day.mean())}",
        value={"night": round(float(night.mean()), 2), "day": round(float(day.mean()), 2)},
        query=(
            "d = delivered[delivered.since_launch]\n"
            "d.groupby('is_night').gmv.mean()"
        ),
        notes=(
            "GMV is the gross value before discounts, as the brief defines it "
            f"({len(night):,} night orders, {len(day):,} day orders)."
        ),
    )


def q5_on_time(c: CleanData) -> Answer:
    d = since_launch_delivered(c)
    night = d[d["is_night"]]["on_time"].mean() * 100
    day = d[~d["is_night"]]["on_time"].mean() * 100
    return Answer(
        qid=5,
        question="What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?",
        answer=f"Night {pct(night)} \u00b7 Day {pct(day)}",
        value={"night": round(float(night), 4), "day": round(float(day), 4)},
        query=(
            "d = delivered[delivered.since_launch]\n"
            "d['on_time'] = d.delivered_minutes <= d.promised_minutes\n"
            "d.groupby('is_night').on_time.mean() * 100"
        ),
    )


def _margin_inputs(c: CleanData) -> tuple[pd.DataFrame, float]:
    """Delivered orders since launch with revenue and direct cost columns."""
    costs = c.dataset.costs
    d = since_launch_delivered(c).copy()
    d["rider_cost"] = d["hour_ist"].map(costs.rider_cost_by_hour).astype(float)
    d["net_revenue"] = (
        costs.gross_margin_on_goods * (d["gmv"] - d["discount"]) + d["delivery_fee"]
    )
    d["packaging_cost"] = costs.packaging_cost_per_order
    d["contribution_before_store"] = (
        d["net_revenue"] - d["rider_cost"] - d["packaging_cost"]
    )
    night_store_total = (
        costs.night_store_cost_per_store_per_night
        * c.night_enabled_stores
        * c.nights_since_launch
    )
    return d, night_store_total


def q6_contribution_margin(c: CleanData) -> Answer:
    d, night_store_total = _margin_inputs(c)
    night = d[d["is_night"]]
    day = d[~d["is_night"]]

    night_cm = night["contribution_before_store"].sum() - night_store_total
    day_cm = day["contribution_before_store"].sum()
    night_per_order = night_cm / len(night)
    day_per_order = day_cm / len(day)

    table = pd.DataFrame(
        [
            {
                "segment": "night",
                "orders": len(night),
                "net_revenue": night["net_revenue"].sum(),
                "rider_cost": night["rider_cost"].sum(),
                "packaging_cost": night["packaging_cost"].sum(),
                "night_store_cost": night_store_total,
                "contribution": night_cm,
                "per_order": night_per_order,
            },
            {
                "segment": "day",
                "orders": len(day),
                "net_revenue": day["net_revenue"].sum(),
                "rider_cost": day["rider_cost"].sum(),
                "packaging_cost": day["packaging_cost"].sum(),
                "night_store_cost": 0.0,
                "contribution": day_cm,
                "per_order": day_per_order,
            },
        ]
    )
    return Answer(
        qid=6,
        question=(
            "What is the contribution margin per order for night and for day orders since launch "
            "(net revenue after discounts, minus rider, packaging and night store cost, including "
            "store-nights with no orders)?"
        ),
        answer=f"Night {inr(night_per_order)} \u00b7 Day {inr(day_per_order)}",
        value={
            "night": round(float(night_per_order), 2),
            "day": round(float(day_per_order), 2),
            "night_total": round(float(night_cm), 2),
            "day_total": round(float(day_cm), 2),
            "night_store_cost_total": round(float(night_store_total), 2),
        },
        query=(
            "d['net_revenue'] = 0.22 * (d.gmv - d.discount) + d.delivery_fee\n"
            "d['rider_cost']  = d.hour_ist.map(rider_cost_by_hour)\n"
            "night_store_cost = 2300 * 16 night-enabled stores * nights_since_launch\n"
            "cm = net_revenue - rider_cost - 7.0 [- night_store_cost for night]\n"
            "cm.groupby('is_night').sum() / orders_per_segment"
        ),
        notes=(
            f"Night store cost is {inr(night_store_total)}: "
            f"{c.night_enabled_stores} night-enabled stores \u00d7 {c.nights_since_launch} nights "
            f"since launch \u00d7 \u20b92,300, charged in full including store-nights with no orders. "
            "Refunds are not netted out of revenue here (see the note under the table)."
        ),
        table=table,
    )


def q7_worst_city_night_margin(c: CleanData) -> Answer:
    d, night_store_total = _margin_inputs(c)
    night = d[d["is_night"]]
    costs = c.dataset.costs
    rows = []
    for city, grp in night.groupby("city"):
        stores = c.night_enabled_stores_by_city.get(city, 0)
        store_cost = (
            costs.night_store_cost_per_store_per_night * stores * c.nights_since_launch
        )
        cm = grp["contribution_before_store"].sum() - store_cost
        rows.append(
            {
                "city": city,
                "night_orders": len(grp),
                "night_store_cost": store_cost,
                "contribution": cm,
                "per_night_order": cm / len(grp),
            }
        )
    table = pd.DataFrame(rows).sort_values("per_night_order")
    worst = table.iloc[0]
    return Answer(
        qid=7,
        question="Which city has the most negative contribution margin per night order?",
        answer=f"{worst['city']}: {inr(worst['per_night_order'])} per night order",
        value={
            "city": worst["city"],
            "per_night_order": round(float(worst["per_night_order"]), 2),
            "all": {
                r["city"]: round(float(r["per_night_order"]), 2)
                for _, r in table.iterrows()
            },
        },
        query=(
            "night = d[d.is_night]\n"
            "store_cost = 2300 * night_stores_in_city * nights_since_launch\n"
            "(night.groupby('city').contribution_before_store.sum() - store_cost) "
            "/ night.groupby('city').size()"
        ),
        notes=(
            "Each city has 4 night-enabled stores, so the per-order store charge falls hardest "
            "on the cities with the fewest night orders."
        ),
        table=table,
    )


def q8_night_repeat_rate(c: CleanData) -> Answer:
    d = since_launch_delivered(c)
    night_orders = d[d["is_night"]]
    per_customer = night_orders.groupby("customer_id").size()
    repeat = (per_customer >= 2).mean() * 100
    return Answer(
        qid=8,
        question=(
            "What is the night repeat rate: of customers with at least one night order since "
            "launch, what % placed 2 or more?"
        ),
        answer=(
            f"{pct(repeat)} ({int((per_customer >= 2).sum()):,} of {len(per_customer):,} "
            "night customers)"
        ),
        value={
            "repeat_rate": round(float(repeat), 4),
            "customers_with_night_order": int(len(per_customer)),
            "customers_with_two_or_more": int((per_customer >= 2).sum()),
        },
        query=(
            "night = delivered[delivered.since_launch & delivered.is_night]\n"
            "per_customer = night.groupby('customer_id').size()\n"
            "(per_customer >= 2).mean() * 100"
        ),
        notes=(
            "Counts delivered night orders only; a customer who ordered once and was refunded "
            "still counts as having placed the order."
        ),
    )


def q9_refund_rate(c: CleanData) -> Answer:
    d = since_launch_delivered(c)
    r = refunds_since_launch(c)
    gmv = d.groupby("is_night")["gmv"].sum()
    refunded = (-r.groupby("base_is_night")["gmv"].sum()).reindex(gmv.index).fillna(0.0)
    rates = (refunded / gmv * 100)
    table = pd.DataFrame(
        {
            "segment": ["night", "day"],
            "gmv": [gmv.get(True, 0.0), gmv.get(False, 0.0)],
            "refunded_gmv": [refunded.get(True, 0.0), refunded.get(False, 0.0)],
            "refund_rate_pct": [rates.get(True, 0.0), rates.get(False, 0.0)],
        }
    )
    return Answer(
        qid=9,
        question="What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?",
        answer=(
            f"Night {pct(rates.get(True, 0.0))} \u00b7 Day {pct(rates.get(False, 0.0))}"
        ),
        value={
            "night": round(float(rates.get(True, 0.0)), 4),
            "day": round(float(rates.get(False, 0.0)), 4),
        },
        query=(
            "gmv      = delivered[delivered.since_launch].groupby('is_night').gmv.sum()\n"
            "refunded = -refunds[refunds.base_since_launch].groupby('base_is_night').gmv.sum()\n"
            "refunded / gmv * 100"
        ),
        notes=(
            "The refund row's own timestamp sits 6 hours after the order, so night/day is taken "
            "from the original order; using the refund row's own time would label every refund "
            "'day' and hide the difference."
        ),
        table=table,
    )


def q10_duplicates(c: CleanData) -> Answer:
    return Answer(
        qid=10,
        question="How many duplicate order rows did you remove?",
        answer=(
            f"{c.stats.duplicate_rows_removed:,} duplicate rows "
            f"({c.stats.duplicate_order_ids:,} order ids captured twice; "
            f"{c.stats.duplicate_rows_byte_identical:,} of the pairs were byte-identical)"
        ),
        value={
            "duplicate_rows_removed": c.stats.duplicate_rows_removed,
            "duplicate_order_ids": c.stats.duplicate_order_ids,
            "byte_identical_pairs": c.stats.duplicate_rows_byte_identical,
        },
        query=(
            "raw.duplicated(subset=['order_id']).sum()   # extra rows for the same order\n"
            "raw.duplicated().sum()                      # identical in every column"
        ),
        notes=(
            "Rule: one row per order_id. Every duplicated pair is the same order captured by both "
            "systems, identical except the city spelling, the timestamp format and source_system; "
            "the app row (already IST, canonical city) is the one kept."
        ),
    )


def q11_utc_rows(c: CleanData) -> Answer:
    n = c.stats.raw_utc_rows
    return Answer(
        qid=11,
        question="How many raw rows have timestamps stamped in UTC?",
        answer=f"{n:,} raw rows",
        value=n,
        query=(
            "raw.created_at.str.endswith('Z').sum()\n"
            "# equivalently: (raw.source_system == 'legacy_pos').sum()"
        ),
        notes=(
            "Every legacy_pos row is stamped in UTC with a trailing Z; every app row is already "
            "IST. UTC rows are shifted +05:30 before any hour-based calculation. This is the raw "
            "count, before duplicate removal."
        ),
    )


def q12_experiment(c: CleanData) -> Answer:
    d = since_launch_delivered(c)
    night = d[d["is_night"]]
    ea = c.dataset.experiment
    users = ea.groupby("experiment_group").size()
    orders = (
        night.merge(ea, on="customer_id", how="inner")
        .groupby("experiment_group")
        .size()
    )
    table = pd.DataFrame({"assigned_users": users, "night_orders": orders}).fillna(0)
    table["night_orders_per_user"] = table["night_orders"] / table["assigned_users"]
    free = float(table.loc["free_delivery", "night_orders_per_user"])
    control = float(table.loc["control", "night_orders_per_user"])
    lift = round((free / control - 1) * 100, 2)
    return Answer(
        qid=12,
        question=(
            "Experiment: how many night orders per assigned user did the free-delivery group and "
            "the control group place since launch, and what is the % lift?"
        ),
        answer=(
            f"Free delivery {free:.4f} \u00b7 Control {control:.4f} \u00b7 lift {pct(lift)}"
        ),
        value={
            "free_delivery_per_user": round(free, 4),
            "control_per_user": round(control, 4),
            "lift_pct": round(float(lift), 4),
        },
        query=(
            "users  = experiment.groupby('experiment_group').size()\n"
            "orders = delivered[delivered.since_launch & delivered.is_night]"
            ".merge(experiment, on='customer_id').groupby('experiment_group').size()\n"
            "per_user = orders / users\n"
            "lift = per_user['free_delivery'] / per_user['control'] - 1"
        ),
        notes=(
            "Denominator is every assigned user in the group, including those who never ordered; "
            "numerator is delivered night orders placed since launch. Every customer in the "
            "experiment file is assigned, and every order's customer is in it."
        ),
        table=table.reset_index(),
    )


REGISTRY = [
    q1_delivered_orders,
    q2_net_gmv_by_city,
    q3_night_share,
    q4_aov,
    q5_on_time,
    q6_contribution_margin,
    q7_worst_city_night_margin,
    q8_night_repeat_rate,
    q9_refund_rate,
    q10_duplicates,
    q11_utc_rows,
    q12_experiment,
]


def compute_all(c: CleanData) -> list[Answer]:
    return [fn(c) for fn in REGISTRY]
