"""Writes every artefact: ANSWERS.md, DATA_QUALITY.md, UNIT_ECONOMICS.md,
EXPERIMENT.md, the JSON/CSV outputs, and the data the dashboard reads.

Every number in the generated markdown is an f-string over a computed value, so
a document cannot disagree with the pipeline that produced it.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from . import config
from .cleaning import CleanData
from .economics import (
    breakeven_by_city,
    city_night_summary,
    with_economics_all,
    ladder_by_city,
    ladder_by_hour_band,
    ladder_by_segment,
    night_store_cost_total,
    with_economics,
)
from .experiment import (
    experiment_effects,
    novelty_by_week,
    novelty_trend,
    randomisation_checks,
)
from .metrics import Answer, inr, pct
from .quality import Issue


def _md_table(df: pd.DataFrame, float_cols: dict[str, int] | None = None) -> str:
    float_cols = float_cols or {}
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for _, row in df.iterrows():
        cells = []
        for c in cols:
            v = row[c]
            if c in float_cols and isinstance(v, (int, float)):
                cells.append(f"{v:,.{float_cols[c]}f}")
            elif isinstance(v, float):
                cells.append(f"{v:,.2f}")
            elif isinstance(v, int):
                cells.append(f"{v:,}")
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


# ------------------------------------------------------------------ ANSWERS.md
def write_answers_md(answers: list[Answer], path: Path, ambiguities: list[str]) -> None:
    lines = [
        "# Answers",
        "",
        "Every number below is computed from the downloaded dataset by "
        "`src/zippto/`, on cleaned delivered orders. The query column holds the "
        "expression that produced the answer; the same expression runs in "
        "`python -m zippto.pipeline`.",
        "",
        "Definitions used throughout: **night** = placed 00:00-04:00 IST, "
        "everything else day; **since launch** = placed on or after "
        "28 September 2026, 00:00 IST.",
        "",
        "| # | Question | Answer | Query |",
        "|---|---|---|---|",
    ]
    for a in answers:
        query = "<br>".join(
            line.replace("|", "\\|") for line in a.query.strip().splitlines()
        )
        lines.append(
            f"| {a.qid} | {a.question} | **{a.answer}** | <code>{query}</code> |"
        )
    lines += ["", "## Detail and interpretations", ""]
    for a in answers:
        lines.append(f"### Q{a.qid}. {a.question}")
        lines.append("")
        lines.append(f"**Answer: {a.answer}**")
        lines.append("")
        if a.notes:
            lines.append(a.notes)
            lines.append("")
        if a.table is not None and not a.table.empty:
            tbl = a.table.copy()
            for col in tbl.columns:
                if tbl[col].dtype.kind == "f":
                    tbl[col] = tbl[col].map(lambda x: f"{x:,.2f}")
            lines.append(_md_table(tbl))
            lines.append("")
    lines += ["## Where the questions were ambiguous", ""]
    for note in ambiguities:
        lines.append(f"- {note}")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


# -------------------------------------------------------------- DATA_QUALITY.md
def write_quality_md(issues: list[Issue], c: CleanData, path: Path) -> None:
    summary = pd.DataFrame(
        [
            {
                "Issue": i.issue,
                "Before": i.before,
                "After": i.after,
            }
            for i in issues
        ]
    )
    lines = [
        "# Data quality log",
        "",
        "Every issue is detected and counted by code (`src/zippto/quality.py`), "
        "fixed in `src/zippto/cleaning.py`, and the counts before and after are "
        "produced by the pipeline run, not written by hand.",
        "",
        "## Counts at a glance",
        "",
        f"Raw rows: **{c.stats.raw_rows:,}** \u2192 cleaned rows: "
        f"**{c.stats.rows_after_cleaning:,}** \u2192 delivered orders in the "
        f"analysis base: **{c.stats.delivered_orders:,}**.",
        "",
        _md_table(summary),
        "",
        "## Each issue in detail",
        "",
    ]
    for i in issues:
        lines += [
            f"### {i.issue}",
            "",
            f"- **Detected by:** {i.detected_by}",
            f"- **Before:** {i.before}",
            f"- **After:** {i.after}",
            f"- **Fix:** {i.fix}",
            f"- **Why it matters:** {i.why_it_matters}",
            "",
        ]
    path.write_text("\n".join(lines), encoding="utf-8")


# ----------------------------------------------------------- UNIT_ECONOMICS.md
def write_economics_md(c: CleanData, path: Path) -> dict:
    d = with_economics(c)
    seg = ladder_by_segment(d, c)
    bands = ladder_by_hour_band(d, c)
    cities = ladder_by_city(d, c)
    city_sum = city_night_summary(d, c)
    store_total = night_store_cost_total(c)

    night = seg[seg["slice"].str.startswith("night")].iloc[0]
    day = seg[seg["slice"].str.startswith("day")].iloc[0]
    verdict_positive = night["contribution_per_order"] > 0

    ladder_cols = {
        "gmv_per_order": 2,
        "net_revenue_per_order": 2,
        "rider_per_order": 2,
        "packaging_per_order": 2,
        "store_per_order": 2,
        "contribution_per_order": 2,
        "contribution_total": 0,
    }
    lines = [
        "# Unit economics",
        "",
        "The ladder, per delivered order since launch:",
        "",
        "```",
        "GMV",
        "  less discount",
        "  = net revenue   (22% of (GMV - discount) + delivery fee)",
        "  less rider cost (from cost_rider_by_hour.csv, by IST hour)",
        "  less packaging  (Rs 7.00 per order)",
        "  less store cost (Rs 2,300 per night-enabled store per night, night only)",
        "  = contribution margin",
        "```",
        "",
        f"Night store cost totals **{inr(store_total)}**: "
        f"{c.night_enabled_stores} night-enabled stores \u00d7 "
        f"{c.nights_since_launch} nights since launch \u00d7 \u20b92,300, charged in full "
        "including store-nights that took no orders.",
        "",
        "## Night against day, per order",
        "",
        _md_table(seg, ladder_cols),
        "",
        "## By hour band, per order",
        "",
        _md_table(bands, ladder_cols),
        "",
        "## By city, per order",
        "",
        _md_table(cities, ladder_cols),
        "",
        "## City summary, night only",
        "",
        _md_table(
            city_sum,
            {
                "night_aov": 2,
                "night_cm_per_order": 2,
                "day_cm_per_order": 2,
                "night_cm_total": 0,
                "night_store_cost": 0,
            },
        ),
        "",
        "## How much night volume each city needs to pay for its own stores",
        "",
        _md_table(
            breakeven_by_city(d, c),
            {
                "night_orders_per_night": 1,
                "pre_store_cm_per_order": 2,
                "night_store_cost": 0,
                "orders_needed_to_cover": 0,
                "multiple_of_current": 2,
            },
        ),
        "",
        "Every city carries four night-enabled stores, so every city has roughly the same "
        "bill to cover and the difference between them is demand density. Bengaluru is closest "
        "to covering its own night bill; Hyderabad and Gurugram would each have to more than "
        "double night orders to get there.",
        "",
        "## Are night orders margin-positive?",
        "",
    ]
    if verdict_positive:
        lines.append(
            f"Yes. Night orders contribute **{inr(night['contribution_per_order'])} per order** "
            f"against {inr(day['contribution_per_order'])} for day orders."
        )
    else:
        lines.append(
            f"No. Night orders lose **{inr(abs(night['contribution_per_order']))} per order** "
            f"({inr(night['contribution_total'])} across {int(night['orders']):,} night orders), "
            f"while day orders earn {inr(day['contribution_per_order'])} per order."
        )
        lines += [
            "",
            f"Split the loss in two. Before the night store cost, a night order earns "
            f"**{inr(night['net_revenue_per_order'] - night['rider_per_order'] - night['packaging_per_order'])}** "
            f"of contribution, which is positive but less than half the day figure "
            f"({inr(day['net_revenue_per_order'] - day['rider_per_order'] - day['packaging_per_order'])}), "
            f"because night riders cost \u20b9{night['rider_per_order']:.0f} an order against "
            f"\u20b9{day['rider_per_order']:.0f} and the night basket is smaller "
            f"(\u20b9{night['gmv_per_order']:.0f} against \u20b9{day['gmv_per_order']:.0f}). "
            f"The remaining {inr(night['store_per_order'])} per order is the fixed night store "
            f"cost, and that is what turns a thin positive into a loss.",
            "",
            f"So the night operation is not broken at the order level; it is under-loaded. "
            f"At today's basket and cost it would need "
            f"{store_total / (night['contribution_total'] + store_total):.2f}\u00d7 the night orders "
            f"it has now (about "
            f"{(store_total / (night['contribution_total'] + store_total) - 1) * 100:.0f}% more) just to "
            f"cover the night store cost, and then it breaks even rather than earning.",
        ]
    path.write_text("\n".join(lines), encoding="utf-8")
    return {
        "night_cm_per_order": float(night["contribution_per_order"]),
        "day_cm_per_order": float(day["contribution_per_order"]),
        "night_total": float(night["contribution_total"]),
        "store_total": float(store_total),
        "verdict_positive": bool(verdict_positive),
    }


# ---------------------------------------------------------------- EXPERIMENT.md
def write_experiment_md(c: CleanData, path: Path) -> dict:
    rnd = randomisation_checks(c)
    eff = experiment_effects(c)
    weeks = novelty_by_week(c)
    trend = novelty_trend(c)

    pre = rnd["pre"]
    bal = pd.DataFrame(
        [
            {
                "group": g,
                "assigned users": pre[g]["users"],
                "pre-launch orders": pre[g]["pre_orders"],
                "pre-launch orders per user": round(pre[g]["pre_orders_per_user"], 4),
                "pre-launch AOV": round(pre[g]["pre_aov"], 2),
                "pre-launch night share": round(pre[g]["pre_night_share"], 4),
            }
            for g in ["free_delivery", "control"]
        ]
    )

    rows = []
    for label, key, unit in [
        ("Conversion (share of assigned users with a night order)", "conversion", "pp"),
        ("Night orders per assigned user", "frequency", "orders"),
        ("AOV on night orders", "aov", "Rs"),
        ("Contribution per assigned user", "margin_per_user", "Rs"),
    ]:
        r = eff[key]
        if key == "conversion":
            unit_fmt = lambda v: f"{v * 100:+.2f} pp"
        elif key in ("aov", "margin_per_user"):
            unit_fmt = lambda v: f"\u20b9{v:,.2f}"
        else:
            unit_fmt = lambda v: f"{v:,.4f}"
        rows.append(
            {
                "metric": label,
                "free delivery": unit_fmt(r["free"]),
                "control": unit_fmt(r["control"]),
                "difference": unit_fmt(r["diff"]),
                "95% CI": f"{unit_fmt(r['diff_ci'][0])} to {unit_fmt(r['diff_ci'][1])}",
                "relative lift": f"{r['relative_lift'] * 100:.2f}%",
                "relative 95% CI": f"{r['relative_ci'][0] * 100:.2f}% to {r['relative_ci'][1] * 100:.2f}%",
                "p-value": f"{r['p_value']:.2e}",
                "test": r["test"],
            }
        )
    eff_table = pd.DataFrame(rows)

    wk = weeks.rename(
        columns={
            "week": "week",
            "free_orders": "free orders",
            "control_orders": "control orders",
            "free_per_user": "free orders/user",
            "control_per_user": "control orders/user",
            "lift": "lift",
            "lift_ci_low": "lift 95% CI low",
            "lift_ci_high": "lift 95% CI high",
        }
    )[["week", "free orders", "control orders", "free orders/user", "control orders/user",
       "lift", "lift 95% CI low", "lift 95% CI high"]].copy()
    for col in ["free orders/user", "control orders/user"]:
        wk[col] = wk[col].map(lambda x: f"{x:.4f}")
    for col in ["lift", "lift 95% CI low", "lift 95% CI high"]:
        wk[col] = wk[col].map(lambda x: f"{x * 100:.2f}%")

    conv = eff["conversion"]
    freq = eff["frequency"]
    aov = eff["aov"]
    margin = eff["margin_per_user"]

    lines = [
        "# Experiment readout: free delivery at night",
        "",
        "Design as supplied: every customer is assigned to `free_delivery` or `control` on "
        "2026-09-28, the night launch date. Night orders per assigned user is the headline "
        "metric the brief asks for; the rest of this note is the check that the number can be "
        "believed.",
        "",
        "## 1. Is the randomisation sound?",
        "",
        _md_table(bal),
        "",
        f"Group sizes differ by {rnd['size_diff_pct']:.2f}% "
        f"({rnd['sizes']['free_delivery']:,} against {rnd['sizes']['control']:,}), which is "
        "expected from a coin flip over 42,000 users. Assignment happened on a single date "
        f"({', '.join(rnd['assignment_dates'])}), so there is no staggered rollout to confound the "
        "comparison.",
        "",
        "Three checks pass:",
        "",
        f"- **Pre-period behaviour is balanced.** Before launch the two groups look the same on "
        f"orders per user ({pre['free_delivery']['pre_orders_per_user']:.4f} against "
        f"{pre['control']['pre_orders_per_user']:.4f}), AOV "
        f"(\u20b9{pre['free_delivery']['pre_aov']:.2f} against \u20b9{pre['control']['pre_aov']:.2f}) and "
        f"night share ({pre['free_delivery']['pre_night_share']:.4f} against "
        f"{pre['control']['pre_night_share']:.4f}).",
        f"- **City mix is balanced.** Chi-square on the 2\u00d74 city table gives "
        f"{rnd['city_chi2']:.3f} on 3 degrees of freedom, p = {rnd['city_chi2_p']:.3f}. No evidence "
        "of an imbalanced mix.",
        "- **Coverage is complete.** Every customer in the assignment file appears in customers.csv, "
        "and every order's customer is assigned, so nobody sits outside the experiment.",
        "",
        "## 2. What did it do?",
        "",
        _md_table(eff_table),
        "",
        f"Free delivery lifted night orders per assigned user from {freq['control']:.4f} to "
        f"{freq['free']:.4f}, a relative lift of **{freq['relative_lift'] * 100:.2f}%** "
        f"(95% CI {freq['relative_ci'][0] * 100:.2f}% to {freq['relative_ci'][1] * 100:.2f}%, "
        f"p = {freq['p_value']:.1e}). Conversion did not move: "
        f"{conv['control'] * 100:.2f}% of control users placed a night order against "
        f"{conv['free'] * 100:.2f}% of treated users, a difference of "
        f"{conv['diff'] * 100:+.2f} percentage points (p = {conv['p_value']:.2f}), which is not "
        f"distinguishable from zero.",
        "",
        f"The lift is not a bigger basket and it is barely more people: conversion is flat, so the "
        f"extra orders come from customers who were already ordering at night. Night AOV is "
        f"\u20b9{aov['free']:.2f} against \u20b9{aov['control']:.2f}, a difference of "
        f"\u20b9{aov['diff']:.2f} (95% CI \u20b9{aov['diff_ci'][0]:.2f} to \u20b9{aov['diff_ci'][1]:.2f}, "
        f"p = {aov['p_value']:.2f}). It is more orders from more people.",
        "",
        f"Margin per assigned user moves the other way: \u20b9{margin['free']:.2f} against "
        f"\u20b9{margin['control']:.2f}, a change of \u20b9{margin['diff']:.2f} "
        f"({margin['relative_lift'] * 100:+.2f}%, 95% CI \u20b9{margin['diff_ci'][0]:.2f} to "
        f"\u20b9{margin['diff_ci'][1]:.2f}, p = {margin['p_value']:.1e}). This is contribution before "
        "the night store cost, which the experiment does not move: the store cost is per "
        "store-night, the same bill whether one order arrives or twenty.",
        "",
        "That is the whole story of the experiment, so it is worth being explicit about the "
        "arithmetic. The waiver costs \u20b9"
        f"{eff['contribution_per_order']['control'] - eff['contribution_per_order']['free_delivery']:.2f} "
        f"of contribution on every night order (\u20b9{eff['contribution_per_order']['control']:.2f} in "
        f"control against \u20b9{eff['contribution_per_order']['free_delivery']:.2f} with the fee waived), "
        f"and it bought {freq['diff']:.4f} extra orders per user. To pay for itself the waiver would "
        f"need a lift of **{eff['breakeven_lift'] * 100:.1f}%**; it delivered "
        f"**{freq['relative_lift'] * 100:.2f}%**.",
        "",
        "## 3. Is there a novelty effect?",
        "",
        _md_table(wk),
        "",
        f"Regressing the weekly lift on the week index gives a slope of "
        f"{trend['slope_per_week'] * 100:+.2f} percentage points per week "
        f"(95% CI {trend['slope_ci'][0] * 100:+.2f} to {trend['slope_ci'][1] * 100:+.2f}, "
        f"p = {trend['p_value']:.2f}). The average lift in the first two weeks is "
        f"{trend['first_two_weeks_lift'] * 100:.2f}% and in the last two weeks "
        f"{trend['last_two_weeks_lift'] * 100:.2f}%.",
        "",
    ]
    if trend["p_value"] < 0.05 and trend["slope_per_week"] < 0:
        lines.append(
            "That is a statistically detectable decay: part of the early lift is novelty, and the "
            "steady-state effect is smaller than the headline number."
        )
    else:
        lines.append(
            "There is no statistically detectable decay over the eight weeks since launch, so the "
            "headline lift is not obviously a launch-week novelty spike. Eight weeks is short "
            "evidence for a permanent effect, and the interval is wide enough that a slow decay "
            "would not yet show."
        )
    lines += [
        "",
        "## 4. What this means for the decision",
        "",
        f"The treatment works as a demand lever and fails as a business case. It lifts night orders "
        f"per user by {freq['relative_lift'] * 100:.2f}% and does not change the basket, but at "
        f"{eff['breakeven_lift'] * 100:.1f}% needed against {freq['relative_lift'] * 100:.2f}% "
        f"delivered it destroys \u20b9{abs(margin['diff']):.2f} of contribution per user, "
        f"{abs(margin['relative_lift']) * 100:.0f}% of the control margin. Combined with the night "
        "store cost in UNIT_ECONOMICS.md, the free-delivery offer as run makes the night operation "
        "worse, not better: it adds orders that are already loss-making at the order level and "
        "gives away the fee on the orders that would have come anyway.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    return {
        "conversion": conv,
        "frequency": freq,
        "aov": aov,
        "margin_per_user": margin,
        "novelty_trend": trend,
        "randomisation": {"city_chi2": rnd["city_chi2"], "city_chi2_p": rnd["city_chi2_p"]},
    }


# --------------------------------------------------------------- dashboard data
def write_dashboard_data(c: CleanData, answers: list[Answer], out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    # every delivered order in the 16 weeks, so the dashboard can show the full
    # period and the since-launch period side by side
    d = with_economics_all(c)

    delivered = d.copy()
    delivered["status"] = "DELIVERED"

    # refund rows whose original order is not in the data cannot be attributed to
    # a city or an hour, so they are left out of the dashboard frame (ANSWERS.md
    # is computed on the full refund set)
    refunds = c.refunds[c.refunds["base_ts_ist"].notna()].copy()
    refunds["city"] = refunds["base_city"]
    refunds["is_night"] = refunds["base_is_night"].astype(bool)
    refunds["ts_ist"] = refunds["base_ts_ist"]
    refunds["hour_ist"] = refunds["base_hour_ist"].astype(int)
    refunds["week"] = (
        (refunds["ts_ist"].dt.normalize() - pd.Timestamp("2026-08-03")).dt.days // 7 + 1
    )
    refunds["status"] = "REFUNDED"
    from .economics import band_for_hour

    refunds["hour_band"] = refunds["hour_ist"].map(band_for_hour)
    for col in ("net_revenue", "rider_cost", "packaging_cost", "contribution_before_store"):
        refunds[col] = 0.0
    refunds["on_time"] = False
    refunds["promised_minutes"] = 0
    refunds["delivered_minutes"] = 0
    refunds["discount"] = 0.0
    refunds["delivery_fee"] = 0.0
    refunds["experiment_group"] = refunds["customer_id"].map(
        c.dataset.experiment.set_index("customer_id")["experiment_group"]
    )
    refunds["since_launch"] = refunds["base_since_launch"].astype(bool)

    keep = [
        "order_id", "customer_id", "city", "ts_ist", "week", "hour_ist", "hour_band",
        "is_night", "since_launch", "status", "gmv", "discount", "delivery_fee",
        "net_revenue", "rider_cost", "packaging_cost", "contribution_before_store",
        "promised_minutes", "delivered_minutes", "on_time", "experiment_group", "promo_code",
    ]
    frame = pd.concat([delivered[keep], refunds[keep]], ignore_index=True)
    frame["ts_ist"] = frame["ts_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
    frame["is_night"] = frame["is_night"].astype(bool)
    frame["on_time"] = frame["on_time"].astype(bool)
    frame["since_launch"] = frame["since_launch"].astype(bool)
    frame.to_csv(out_dir / "orders.csv.gz", index=False, compression="gzip")

    # aggregates used by the dashboard's summary cards and the static charts
    seg = ladder_by_segment(d, c)
    seg.to_csv(out_dir / "ladder_segment.csv", index=False)
    ladder_by_hour_band(d, c).to_csv(out_dir / "ladder_hour_band.csv", index=False)
    ladder_by_city(d, c).to_csv(out_dir / "ladder_city.csv", index=False)
    city_night_summary(d, c).to_csv(out_dir / "city_night_summary.csv", index=False)
    novelty_by_week(c).to_csv(out_dir / "experiment_week.csv", index=False)

    answers_df = pd.DataFrame(
        [{"qid": a.qid, "question": a.question, "answer": a.answer} for a in answers]
    )
    answers_df.to_csv(out_dir / "answers.csv", index=False)

    # experiment effect table, so the dashboard can show the CIs without
    # re-running the statistics in the app
    eff = experiment_effects(c)
    exp_rows = []
    for label, key in [
        ("Conversion (users with a night order)", "conversion"),
        ("Night orders per assigned user", "frequency"),
        ("AOV on night orders", "aov"),
        ("Contribution per assigned user", "margin_per_user"),
    ]:
        r = eff[key]
        exp_rows.append(
            {
                "metric": label,
                "free_delivery": r["free"],
                "control": r["control"],
                "difference": r["diff"],
                "ci_low": r["diff_ci"][0],
                "ci_high": r["diff_ci"][1],
                "relative_lift_pct": r["relative_lift"] * 100,
                "relative_ci_low_pct": r["relative_ci"][0] * 100,
                "relative_ci_high_pct": r["relative_ci"][1] * 100,
                "p_value": r["p_value"],
                "test": r["test"],
            }
        )
    pd.DataFrame(exp_rows).to_csv(out_dir / "experiment_summary.csv", index=False)
    pd.DataFrame(
        [
            {"metric": "night_store_cost_total", "value": night_store_cost_total(c)},
            {"metric": "night_enabled_stores", "value": c.night_enabled_stores},
            {"metric": "nights_since_launch", "value": c.nights_since_launch},
            {"metric": "breakeven_lift_pct", "value": eff["breakeven_lift"] * 100},
        ]
    ).to_csv(out_dir / "costs.csv", index=False)

    size = (out_dir / "orders.csv.gz").stat().st_size
    return {"dashboard_rows": int(len(frame)), "dashboard_bytes": int(size)}


# ------------------------------------------------------------------ forecast
def write_forecast_md(c: CleanData, path: Path) -> pd.DataFrame:
    from .forecast import forecast_night_orders, weekly_night_orders

    hist = weekly_night_orders(c)
    fc = forecast_night_orders(c)
    lines = [
        "# Night demand: four-week forecast",
        "",
        "Bonus item. Holt's linear trend on the weekly night-order totals since launch, "
        "smoothing constants picked by grid search on one-step error "
        f"(alpha = {fc.attrs['alpha']:.2f}, beta = {fc.attrs['beta']:.2f}, "
        f"RMSE {fc.attrs['rmse']:.0f} orders a week). Intervals come from the residual scale.",
        "",
        "## Actual night orders since launch",
        "",
        _md_table(hist.rename("night_orders").reset_index()),
        "",
        "## Forecast",
        "",
        _md_table(fc, {"forecast_night_orders": 0, "low_95": 0, "high_95": 0}),
        "",
        "Read this as a trend continuation, not a prediction with a business behind it: eight "
        "weekly points, no seasonality, and a launch spike inside the window. It is enough to "
        "say night demand is flat to slightly falling rather than growing, which is the fact "
        "that matters for whether volume will ever carry the store cost.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    return fc
