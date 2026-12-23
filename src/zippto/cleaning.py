"""Cleaning stage.

Every rule here is a documented decision; the reasoning for each one lives in
CLEANING.md and the counts are printed by the pipeline so they can be audited.
The rules, in the order they are applied:

1. Parse ``created_at`` and normalise every timestamp to IST.
2. Remove duplicate order rows (same ``order_id`` captured twice).
3. Drop test orders (``is_test == True``).
4. Canonicalise the four city spellings.
5. Split refund rows out and link them to the order they refund.
6. Flag night orders and "since launch" on the IST timestamp.
7. Keep delivered orders as the analysis base; cancelled orders leave the base.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import config
from .io import Dataset


@dataclass
class CleaningStats:
    raw_rows: int = 0
    raw_utc_rows: int = 0
    duplicate_rows_removed: int = 0
    duplicate_rows_byte_identical: int = 0
    duplicate_order_ids: int = 0
    test_rows_removed: int = 0
    city_values_canonicalised: int = 0
    rows_after_cleaning: int = 0
    delivered_orders: int = 0
    refund_rows: int = 0
    cancelled_orders: int = 0
    first_order_ist: str = ""
    last_order_ist: str = ""
    extra: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class CleanData:
    """Cleaned orders plus the derived facts every question needs."""

    orders: pd.DataFrame          # cleaned, all statuses, one row per order
    delivered: pd.DataFrame       # delivered orders only (the analysis base)
    refunds: pd.DataFrame         # refund rows, linked to their base order
    stats: CleaningStats
    nights_since_launch: int
    night_enabled_stores: int
    night_enabled_stores_by_city: dict[str, int]
    dataset: Dataset


def parse_timestamps(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with ``ts_ist`` and ``is_utc`` columns.

    ``legacy_pos`` rows are stamped in UTC (they end in ``Z``); ``app`` rows are
    already IST. Both are parsed without applying an offset, then the UTC rows
    are shifted +05:30 so every row sits on one IST clock.
    """
    out = df.copy()
    out["is_utc"] = out["created_at"].astype(str).str.strip().str.endswith("Z")
    naive = pd.to_datetime(
        out["created_at"].astype(str).str.replace("Z", "", regex=False).str.strip(),
        format="mixed",
    )
    out["ts_ist"] = naive.where(~out["is_utc"], naive + pd.Timedelta(minutes=330))
    return out


def canonical_city(series: pd.Series) -> pd.Series:
    key = series.astype(str).str.strip().str.lower()
    mapped = key.map(config.CITY_ALIASES)
    # Any spelling we have never seen is kept as-is rather than silently dropped.
    return mapped.fillna(series.astype(str).str.strip())


def remove_duplicates(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Drop repeated ``order_id`` rows, keeping the row that needs least repair.

    The same order appears twice when it was captured by both the app and the
    legacy POS: identical in every field except ``city`` spelling, timestamp
    format and ``source_system``. We keep the app row (already IST, canonical
    city) and count how many rows disappear.
    """
    before = len(df)
    exact = int(df.duplicated().sum())
    dup_ids = int(df.duplicated(subset=["order_id"]).sum())
    ordered = df.sort_values(
        ["order_id", "is_utc"], kind="stable"
    )  # is_utc=False (app, IST) sorts first
    deduped = ordered.drop_duplicates(subset=["order_id"], keep="first")
    deduped = deduped.sort_index()
    stats = {
        "removed": before - len(deduped),
        "byte_identical": exact,
        "duplicate_order_ids": dup_ids,
    }
    return deduped, stats


def build_clean_data(ds: Dataset) -> CleanData:
    orders = parse_timestamps(ds.orders)
    stats = CleaningStats(raw_rows=len(orders), raw_utc_rows=int(orders["is_utc"].sum()))

    # --- duplicates
    orders, dup_stats = remove_duplicates(orders)
    stats.duplicate_rows_removed = dup_stats["removed"]
    stats.duplicate_rows_byte_identical = dup_stats["byte_identical"]
    stats.duplicate_order_ids = dup_stats["duplicate_order_ids"]

    # --- test orders
    is_test = orders["is_test"].astype(str).str.strip().str.lower().eq("true")
    stats.test_rows_removed = int(is_test.sum())
    orders = orders[~is_test].copy()

    # --- cities
    canonical = canonical_city(orders["city"])
    stats.city_values_canonicalised = int((canonical != orders["city"]).sum())
    orders["city"] = canonical

    # --- numeric columns
    for col in ("gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"):
        orders[col] = pd.to_numeric(orders[col], errors="coerce")

    # --- time flags
    orders["hour_ist"] = orders["ts_ist"].dt.hour
    orders["order_date"] = orders["ts_ist"].dt.normalize()
    orders["is_night"] = orders["hour_ist"].between(
        config.NIGHT_START_HOUR, config.NIGHT_END_HOUR - 1
    )
    orders["since_launch"] = orders["ts_ist"] >= pd.Timestamp(config.LAUNCH_DATE)
    orders["base_id"] = orders["order_id"].str.replace(
        config.REFUND_SUFFIX, "", regex=False
    )

    stats.rows_after_cleaning = len(orders)
    stats.first_order_ist = str(orders["ts_ist"].min())
    stats.last_order_ist = str(orders["ts_ist"].max())

    delivered = orders[orders["status"] == config.STATUS_DELIVERED].copy()
    delivered["on_time"] = delivered["delivered_minutes"] <= delivered["promised_minutes"]
    stats.delivered_orders = len(delivered)

    # --- refunds, linked to the order they refund
    refunds = orders[orders["status"] == config.STATUS_REFUNDED].copy()
    stats.refund_rows = len(refunds)
    stats.cancelled_orders = int((orders["status"] == config.STATUS_CANCELLED).sum())

    base = delivered.drop_duplicates("order_id").set_index("order_id")
    for src, dst in [
        ("ts_ist", "base_ts_ist"),
        ("is_night", "base_is_night"),
        ("city", "base_city"),
        ("since_launch", "base_since_launch"),
        ("customer_id", "base_customer_id"),
        ("store_id", "base_store_id"),
        ("hour_ist", "base_hour_ist"),
    ]:
        refunds[dst] = refunds["base_id"].map(base[src])
    for col in ("base_is_night", "base_since_launch"):
        refunds[col] = refunds[col].astype("boolean").fillna(False)
    stats.extra["refunds_without_base_order"] = int(refunds["base_is_night"].isna().sum())

    # --- night capacity: how many store-nights we have to pay for
    night_stores = ds.stores[ds.stores["night_enabled"]]
    night_enabled_stores = int(len(night_stores))
    by_city = (
        night_stores.groupby("city").size().astype(int).to_dict()
        if night_enabled_stores
        else {}
    )

    nights = _nights_since_launch(delivered)

    return CleanData(
        orders=orders,
        delivered=delivered,
        refunds=refunds,
        stats=stats,
        nights_since_launch=nights,
        night_enabled_stores=night_enabled_stores,
        night_enabled_stores_by_city=by_city,
        dataset=ds,
    )


def _nights_since_launch(delivered: pd.DataFrame) -> int:
    """Count every night (00:00-04:00 IST) from launch to the last delivered order.

    Night store cost is charged per store per night, including nights on which a
    store took no orders, so the count comes from the calendar, not the orders.
    """
    if delivered.empty:
        return 0
    first = pd.Timestamp(config.LAUNCH_DATE).normalize()
    last = delivered["ts_ist"].max().normalize()
    if last < first:
        return 0
    return int((last - first).days) + 1
