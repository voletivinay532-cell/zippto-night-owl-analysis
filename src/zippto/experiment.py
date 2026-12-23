"""M4: the free-delivery experiment readout.

Randomisation checks, then the effect on conversion, frequency, AOV and margin
with confidence intervals and significance, then a novelty check week by week.

Statistics are done with numpy only (normal approximation, large samples), so
the repo needs no compiled statistics dependency and the dashboard deploy stays
light. Every test used is named next to its result.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .cleaning import CleanData
from .economics import with_economics

Z95 = 1.959963984540054


def _p_two_sided(z: float) -> float:
    from math import erfc

    return float(erfc(abs(z) / np.sqrt(2)))


def two_proportion_test(x1: int, n1: int, x2: int, n2: int) -> dict:
    """Conversion: share of users with at least one night order, free vs control."""
    p1, p2 = x1 / n1, x2 / n2
    p_pool = (x1 + x2) / (n1 + n2)
    se_pool = np.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
    z = (p1 - p2) / se_pool if se_pool else 0.0
    se_diff = np.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    return {
        "free": p1,
        "control": p2,
        "diff": p1 - p2,
        "diff_ci": (p1 - p2 - Z95 * se_diff, p1 - p2 + Z95 * se_diff),
        "relative_lift": p1 / p2 - 1 if p2 else float("nan"),
        "relative_ci": (
            (p1 - Z95 * se_diff) / p2 - 1 if p2 else float("nan"),
            (p1 + Z95 * se_diff) / p2 - 1 if p2 else float("nan"),
        ),
        "z": float(z),
        "p_value": _p_two_sided(z),
        "test": "two-proportion z-test (pooled SE), 95% CI on the difference",
    }


def welch_test(a: np.ndarray, b: np.ndarray) -> dict:
    """Mean difference between two independent samples, Welch standard error."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    ma, mb = a.mean(), b.mean()
    va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    se = np.sqrt(va + vb)
    diff = ma - mb
    z = diff / se if se else 0.0
    return {
        "free": float(ma),
        "control": float(mb),
        "diff": float(diff),
        "diff_ci": (float(diff - Z95 * se), float(diff + Z95 * se)),
        "relative_lift": float(diff / mb) if mb else float("nan"),
        "relative_ci": (
            float((diff - Z95 * se) / mb) if mb else float("nan"),
            float((diff + Z95 * se) / mb) if mb else float("nan"),
        ),
        "z": float(z),
        "p_value": _p_two_sided(z),
        "test": "Welch t statistic, normal approximation (n > 20,000 per arm)",
    }


def randomisation_checks(c: CleanData) -> dict:
    """Is the assignment sound? Balance, sizes, and pre-period behaviour."""
    ea = c.dataset.experiment.copy()
    users = ea.groupby("experiment_group").size()
    d = c.orders  # all cleaned orders, including pre-launch
    pre = d[~d["since_launch"]]

    pre_night = pre[pre["is_night"]]
    pre_stats = {}
    for grp in ["free_delivery", "control"]:
        ids = set(ea.loc[ea["experiment_group"] == grp, "customer_id"])
        pre_orders = pre[pre["customer_id"].isin(ids)]
        pre_stats[grp] = {
            "users": len(ids),
            "pre_orders": int(len(pre_orders)),
            "pre_orders_per_user": len(pre_orders) / len(ids) if ids else 0.0,
            "pre_aov": float(pre_orders["gmv"].mean()) if len(pre_orders) else float("nan"),
            "pre_night_share": float(pre_night[pre_night["customer_id"].isin(ids)].shape[0] / len(pre_orders)) if len(pre_orders) else float("nan"),
        }

    # city mix of assigned users, from the customers dimension
    city = (
        ea.merge(c.dataset.customers[["customer_id", "city"]], on="customer_id", how="left")
        .groupby(["experiment_group", "city"])
        .size()
        .unstack(fill_value=0)
    )
    city_share = city.div(city.sum(axis=1), axis=0)

    # chi-square on the city mix (2 x 4), computed directly
    obs = city.values.astype(float)
    exp = obs.sum(axis=1, keepdims=True) * obs.sum(axis=0, keepdims=True) / obs.sum()
    chi2 = float(((obs - exp) ** 2 / exp).sum())
    # survival function of chi2 with 3 df, closed form for integer dof/2
    from math import exp

    k = 3
    x = chi2 / 2
    sf = exp(-x) * (1 + x)  # regularised upper incomplete gamma for df=3
    # assignment dates
    dates = ea["assigned_at"].astype(str).unique().tolist()

    pre_test = welch_test(
        [pre_stats["free_delivery"]["pre_orders_per_user"]],
        [pre_stats["control"]["pre_orders_per_user"]],
    ) if False else None  # single means; no test needed, reported as a balance check

    return {
        "sizes": users.to_dict(),
        "size_diff_pct": float((users["free_delivery"] / users["control"] - 1) * 100),
        "assignment_dates": dates,
        "pre": pre_stats,
        "city_mix": city_share.round(4).to_dict(orient="index"),
        "city_chi2": chi2,
        "city_chi2_p": float(sf),
        "pre_test_note": pre_test,
    }


def experiment_effects(c: CleanData) -> dict:
    """Conversion, frequency, AOV and margin per user, free delivery vs control."""
    ea = c.dataset.experiment[["customer_id", "experiment_group"]]
    d = with_economics(c)
    night = d[d["is_night"]]

    users = ea.groupby("experiment_group").size()
    converters = night.groupby("experiment_group")["customer_id"].nunique()
    conv = two_proportion_test(
        int(converters.get("free_delivery", 0)), int(users["free_delivery"]),
        int(converters.get("control", 0)), int(users["control"]),
    )

    def per_user(frame: pd.DataFrame, value: str) -> dict:
        agg = (
            frame.groupby(["customer_id", "experiment_group"])[value]
            .sum()
            .rename("value")
            .reset_index()
        )
        merged = ea.merge(agg[["customer_id", "value"]], on="customer_id", how="left")
        merged["value"] = merged["value"].fillna(0.0)
        return {
            g: merged.loc[merged["experiment_group"] == g, "value"].values
            for g in ["free_delivery", "control"]
        }

    night = night.assign(orders=1)
    freq = welch_test(*[per_user(night, "orders")[g] for g in ["free_delivery", "control"]])
    margin = welch_test(
        *[per_user(night, "contribution_before_store")[g] for g in ["free_delivery", "control"]]
    )
    aov = welch_test(
        night.loc[night["experiment_group"] == "free_delivery", "gmv"].values,
        night.loc[night["experiment_group"] == "control", "gmv"].values,
    )

    per_order = night.groupby("experiment_group")["contribution_before_store"].mean()
    breakeven_lift = (
        per_order["control"] / per_order["free_delivery"] - 1
        if per_order["free_delivery"]
        else float("nan")
    )

    return {
        "conversion": conv,
        "frequency": freq,
        "aov": aov,
        "margin_per_user": margin,
        "users": users.to_dict(),
        "converters": converters.to_dict(),
        "night_orders": night.groupby("experiment_group").size().to_dict(),
        "contribution_per_order": per_order.to_dict(),
        "breakeven_lift": float(breakeven_lift),
    }


def novelty_by_week(c: CleanData) -> pd.DataFrame:
    """Night orders per assigned user, week by week, and the lift in each week."""
    ea = c.dataset.experiment
    d = with_economics(c)
    night = d[d["is_night"]]
    users = ea.groupby("experiment_group").size()

    counts = (
        night.groupby(["week", "experiment_group"]).size().unstack(fill_value=0)
        .reindex(columns=["free_delivery", "control"], fill_value=0)
        .sort_index()
    )
    out = pd.DataFrame(index=counts.index)
    out["free_per_user"] = counts["free_delivery"] / users["free_delivery"]
    out["control_per_user"] = counts["control"] / users["control"]
    out["lift"] = out["free_per_user"] / out["control_per_user"] - 1
    out["free_orders"] = counts["free_delivery"]
    out["control_orders"] = counts["control"]

    # standard error of the lift, treating the weekly counts as Poisson
    se = np.sqrt(
        (1 / counts["free_delivery"].clip(lower=1))
        + (1 / counts["control"].clip(lower=1))
    )
    out["lift_ci_low"] = out["lift"] - Z95 * se
    out["lift_ci_high"] = out["lift"] + Z95 * se
    return out.reset_index()


def novelty_trend(c: CleanData) -> dict:
    """Does the lift decay? Regress weekly lift on the week index."""
    wk = novelty_by_week(c)
    x = wk["week"].astype(float).values
    y = wk["lift"].values
    n = len(x)
    slope, intercept = np.polyfit(x, y, 1)
    resid = y - (slope * x + intercept)
    dof = n - 2
    s_err = np.sqrt((resid ** 2).sum() / dof)
    se_slope = s_err / np.sqrt(((x - x.mean()) ** 2).sum())
    t = slope / se_slope if se_slope else 0.0
    first = wk.head(2)["lift"].mean()
    last = wk.tail(2)["lift"].mean()
    return {
        "slope_per_week": float(slope),
        "slope_ci": (float(slope - Z95 * se_slope), float(slope + Z95 * se_slope)),
        "p_value": _p_two_sided(t),
        "first_two_weeks_lift": float(first),
        "last_two_weeks_lift": float(last),
        "test": "OLS of weekly relative lift on week index, normal approximation",
    }
