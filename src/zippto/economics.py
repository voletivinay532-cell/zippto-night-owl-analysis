"""M2: the unit-economics ladder.

GMV -> net revenue after discounts -> minus rider cost -> minus packaging ->
minus store cost -> contribution margin, per order, by hour band and by city.
The ladder is the same object in every table here so the numbers add up.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .cleaning import CleanData

# Hour bands, defined once. Night is 00:00-03:59 IST exactly as the brief defines it.
HOUR_BANDS = [
    ("00-03 night", 0, 3),
    ("04-05", 4, 5),
    ("06-09", 6, 9),
    ("10-13", 10, 13),
    ("14-17", 14, 17),
    ("18-21", 18, 21),
    ("22-23", 22, 23),
]


def band_for_hour(hour: int) -> str:
    for name, lo, hi in HOUR_BANDS:
        if lo <= hour <= hi:
            return name
    return "unknown"


def week_index(ts: pd.Series) -> pd.Series:
    """Week 1 starts Monday 3 August 2026, the first day in the dataset."""
    start = pd.Timestamp("2026-08-03")
    return ((ts.dt.normalize() - start).dt.days // 7 + 1).astype("Int64")


@dataclass
class Ladder:
    """A per-order margin ladder for one slice of orders."""

    orders: int
    gmv: float
    discount: float
    net_revenue: float
    rider_cost: float
    packaging_cost: float
    store_cost: float
    contribution: float

    @property
    def gmv_per_order(self) -> float:
        return self.gmv / self.orders if self.orders else 0.0

    @property
    def aov(self) -> float:
        return self.gmv / self.orders if self.orders else 0.0

    @property
    def net_revenue_per_order(self) -> float:
        return self.net_revenue / self.orders if self.orders else 0.0

    @property
    def rider_per_order(self) -> float:
        return self.rider_cost / self.orders if self.orders else 0.0

    @property
    def packaging_per_order(self) -> float:
        return self.packaging_cost / self.orders if self.orders else 0.0

    @property
    def store_per_order(self) -> float:
        return self.store_cost / self.orders if self.orders else 0.0

    @property
    def contribution_per_order(self) -> float:
        return self.contribution / self.orders if self.orders else 0.0

    def as_row(self, label: str) -> dict:
        return {
            "slice": label,
            "orders": self.orders,
            "gmv_per_order": self.gmv_per_order,
            "net_revenue_per_order": self.net_revenue_per_order,
            "rider_per_order": self.rider_per_order,
            "packaging_per_order": self.packaging_per_order,
            "store_per_order": self.store_per_order,
            "contribution_per_order": self.contribution_per_order,
            "contribution_total": self.contribution,
        }


def with_economics(c: CleanData, since_launch: bool = True) -> pd.DataFrame:
    """Delivered orders with every ladder rung as a column.

    ``since_launch=True`` is the analysis base for the twelve questions;
    ``False`` keeps all 16 weeks for the dashboard's full-period view.
    """
    costs = c.dataset.costs
    d = c.delivered[c.delivered["since_launch"]].copy() if since_launch else c.delivered.copy()
    d["week"] = week_index(d["ts_ist"])
    d["hour_band"] = d["hour_ist"].map(band_for_hour)
    d["rider_cost"] = d["hour_ist"].map(costs.rider_cost_by_hour).astype(float)
    d["net_revenue"] = (
        costs.gross_margin_on_goods * (d["gmv"] - d["discount"]) + d["delivery_fee"]
    )
    d["packaging_cost"] = costs.packaging_cost_per_order
    d["contribution_before_store"] = (
        d["net_revenue"] - d["rider_cost"] - d["packaging_cost"]
    )
    ea = c.dataset.experiment[["customer_id", "experiment_group"]]
    d = d.merge(ea, on="customer_id", how="left")
    return d


def night_store_cost_total(c: CleanData) -> float:
    return (
        c.dataset.costs.night_store_cost_per_store_per_night
        * c.night_enabled_stores
        * c.nights_since_launch
    )


def ladder_for(df: pd.DataFrame, store_cost: float = 0.0) -> Ladder:
    return Ladder(
        orders=len(df),
        gmv=float(df["gmv"].sum()),
        discount=float(df["discount"].sum()),
        net_revenue=float(df["net_revenue"].sum()),
        rider_cost=float(df["rider_cost"].sum()),
        packaging_cost=float(df["packaging_cost"].sum()),
        store_cost=float(store_cost),
        contribution=float(df["contribution_before_store"].sum()) - float(store_cost),
    )


def ladder_by_segment(d: pd.DataFrame, c: CleanData) -> pd.DataFrame:
    store_total = night_store_cost_total(c)
    rows = []
    night = d[d["is_night"]]
    day = d[~d["is_night"]]
    rows.append(ladder_for(night, store_total).as_row("night (00-03)"))
    rows.append(ladder_for(day, 0.0).as_row("day (04-23)"))
    rows.append(ladder_for(d, store_total).as_row("all"))
    return pd.DataFrame(rows)


def ladder_by_hour_band(d: pd.DataFrame, c: CleanData) -> pd.DataFrame:
    """Night store cost is charged to the night band only, pro rata to its orders."""
    store_total = night_store_cost_total(c)
    rows = []
    for name, _, _ in HOUR_BANDS:
        grp = d[d["hour_band"] == name]
        if grp.empty:
            continue
        store = store_total if name == "00-03 night" else 0.0
        rows.append(ladder_for(grp, store).as_row(name))
    return pd.DataFrame(rows)


def ladder_by_city(d: pd.DataFrame, c: CleanData) -> pd.DataFrame:
    """Each city pays for its own night-enabled stores, per night since launch."""
    costs = c.dataset.costs
    rows = []
    for city, grp in d.groupby("city"):
        stores = c.night_enabled_stores_by_city.get(city, 0)
        store_total = (
            costs.night_store_cost_per_store_per_night * stores * c.nights_since_launch
        )
        night = grp[grp["is_night"]]
        day = grp[~grp["is_night"]]
        rows.append(ladder_for(night, store_total).as_row(f"{city} night"))
        rows.append(ladder_for(day, 0.0).as_row(f"{city} day"))
    out = pd.DataFrame(rows)
    return out.sort_values(["slice"]).reset_index(drop=True)


def city_night_summary(d: pd.DataFrame, c: CleanData) -> pd.DataFrame:
    """One row per city: night orders, night margin per order, day margin per order."""
    costs = c.dataset.costs
    rows = []
    for city, grp in d.groupby("city"):
        stores = c.night_enabled_stores_by_city.get(city, 0)
        store_total = (
            costs.night_store_cost_per_store_per_night * stores * c.nights_since_launch
        )
        night = ladder_for(grp[grp["is_night"]], store_total)
        day = ladder_for(grp[~grp["is_night"]], 0.0)
        rows.append(
            {
                "city": city,
                "night_orders": night.orders,
                "day_orders": day.orders,
                "night_aov": night.aov,
                "night_cm_per_order": night.contribution_per_order,
                "day_cm_per_order": day.contribution_per_order,
                "night_cm_total": night.contribution,
                "night_store_cost": store_total,
            }
        )
    return pd.DataFrame(rows).sort_values("night_cm_per_order").reset_index(drop=True)


def with_economics_all(c: CleanData) -> pd.DataFrame:
    """Every delivered order in the 16 weeks, with the ladder columns."""
    return with_economics(c, since_launch=False)


def breakeven_by_city(d: pd.DataFrame, c: CleanData) -> pd.DataFrame:
    """Night orders each city would need to cover its own night store bill."""
    costs = c.dataset.costs
    rows = []
    for city, grp in d.groupby("city"):
        night = grp[grp["is_night"]]
        if night.empty:
            continue
        stores = c.night_enabled_stores_by_city.get(city, 0)
        store_total = (
            costs.night_store_cost_per_store_per_night * stores * c.nights_since_launch
        )
        per_order = night["contribution_before_store"].mean()
        rows.append(
            {
                "city": city,
                "night_orders": len(night),
                "night_orders_per_night": len(night) / c.nights_since_launch,
                "pre_store_cm_per_order": per_order,
                "night_store_cost": store_total,
                "orders_needed_to_cover": store_total / per_order if per_order > 0 else float("nan"),
                "multiple_of_current": (store_total / per_order) / len(night) if per_order > 0 else float("nan"),
            }
        )
    return pd.DataFrame(rows).sort_values("multiple_of_current").reset_index(drop=True)
