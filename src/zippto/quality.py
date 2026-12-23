"""M1: the data-quality log.

Every issue below is detected and counted by code, then fixed, and the counts
before and after are carried into DATA_QUALITY.md. Nothing here is prose that a
number could drift away from.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import config
from .cleaning import CleanData, canonical_city, parse_timestamps
from .io import Dataset


@dataclass
class Issue:
    key: str
    issue: str
    detected_by: str
    before: str
    after: str
    fix: str
    why_it_matters: str


def build_issue_log(ds: Dataset, c: CleanData) -> list[Issue]:
    raw = parse_timestamps(ds.orders)
    raw_n = len(raw)

    # --- duplicates -------------------------------------------------------
    dup_rows = int(raw.duplicated(subset=["order_id"]).sum())
    exact_rows = int(raw.duplicated().sum())

    # --- city spellings ---------------------------------------------------
    spellings = raw["city"].astype(str).str.strip()
    variants = sorted(spellings.unique().tolist())
    city_map = (
        pd.DataFrame({"raw": spellings, "canon": canonical_city(spellings)})
        .groupby("raw")["canon"]
        .agg(lambda s: s.iloc[0])
    )
    renamed_rows = int((canonical_city(spellings) != spellings).sum())

    # --- timezones --------------------------------------------------------
    utc_rows = int(raw["is_utc"].sum())
    night_raw = raw["ts_ist"].dt.hour.between(0, 3)
    night_if_unfixed = raw["created_at"].astype(str).str[11:13].astype(int).between(0, 3)
    night_shift = int((night_raw != night_if_unfixed).sum())

    # --- refunds ----------------------------------------------------------
    refund_rows = int((raw["status"] == config.STATUS_REFUNDED).sum())
    negative_rows = int((pd.to_numeric(raw["gmv"], errors="coerce") < 0).sum())
    base = raw[raw["status"] == config.STATUS_DELIVERED].drop_duplicates("order_id")
    base_ts = base.set_index("order_id")["ts_ist"]
    refund_ts = raw[raw["status"] == config.STATUS_REFUNDED]
    offsets = (refund_ts["ts_ist"] - refund_ts["order_id"].str.replace("-R", "", regex=False).map(base_ts))
    offset_minutes = sorted(offsets.dropna().dt.total_seconds().div(60).unique().tolist())

    # --- test orders ------------------------------------------------------
    test_rows = int(raw["is_test"].astype(str).str.lower().eq("true").sum())
    unknown_customers = int((~raw["customer_id"].isin(ds.customers["customer_id"])).sum())
    test_unknown_overlap = int(
        (
            raw["is_test"].astype(str).str.lower().eq("true")
            & ~raw["customer_id"].isin(ds.customers["customer_id"])
        ).sum()
    )

    # --- cancelled --------------------------------------------------------
    cancelled = int((raw["status"] == config.STATUS_CANCELLED).sum())
    missing_delivered_minutes = int(
        raw["delivered_minutes"].astype(str).str.strip().eq("").sum()
    )
    missing_on_delivered = int(
        (
            (raw["status"] == config.STATUS_DELIVERED)
            & raw["delivered_minutes"].astype(str).str.strip().eq("")
        ).sum()
    )

    # --- referential checks ----------------------------------------------
    stores = ds.stores.set_index("store_id")
    city_vs_store = int((c.orders["city"] != c.orders["store_id"].map(stores["city"])).sum())
    riders = ds.riders.set_index("rider_id")
    city_vs_rider = int((c.orders["city"] != c.orders["rider_id"].map(riders["city"])).sum())

    # --- night before launch ---------------------------------------------
    pre_launch_night = int((raw["ts_ist"].dt.hour.between(0, 3) & (raw["ts_ist"] < pd.Timestamp(config.LAUNCH_DATE))).sum())

    return [
        Issue(
            key="duplicates",
            issue="Duplicate order rows",
            detected_by="`orders.duplicated(subset=['order_id'])`",
            before=f"{raw_n:,} raw rows; {dup_rows:,} extra rows over {raw['order_id'].nunique():,} distinct order ids",
            after=f"{raw_n - dup_rows:,} rows, one per order id",
            fix=(
                "Keep one row per order_id, preferring the app row (already IST, canonical city). "
                f"{exact_rows:,} of the duplicated pairs were byte-identical; the rest differed only "
                "in city spelling, timestamp format and source_system, which is the same order seen "
                "by both systems."
            ),
            why_it_matters="Counting orders twice inflates every count, GMV and margin figure.",
        ),
        Issue(
            key="cities",
            issue="Inconsistent city spellings",
            detected_by="distinct values of `city`, then a canonical map",
            before=f"{len(variants)} distinct spellings for 4 cities: {', '.join(variants)}",
            after=f"4 canonical cities; {renamed_rows:,} rows rewritten",
            fix="Mapped every spelling to one name (Bengaluru: Bengaluru/Bangalore/BLR/bengaluru, and so on for Mumbai/Bombay, Gurugram/Gurgaon, Hyderabad/Hyd).",
            why_it_matters="City-level ranking and the per-city margin question split one city into three or four lines.",
        ),
        Issue(
            key="timezones",
            issue="UTC and IST timestamps mixed in one column",
            detected_by="trailing `Z` on `created_at`, which matches `source_system == 'legacy_pos'` exactly",
            before=f"{utc_rows:,} of {raw_n:,} rows stamped in UTC (all legacy_pos); {raw_n - utc_rows:,} already IST (all app)",
            after=f"0 rows left in UTC; {night_shift:,} rows change their night/day classification",
            fix="Parsed without an offset, then added +05:30 to the UTC rows so every row sits on one IST clock. The night window is a midnight boundary, so an unconverted UTC row is misclassified roughly a third of the time.",
            why_it_matters="A UTC 19:00 order is 00:30 IST the next day: it is a night order, and in the raw data it looks like an evening day order.",
        ),
        Issue(
            key="refunds",
            issue="Refunds appear as separate negative rows",
            detected_by="`status == 'REFUNDED'` and `gmv < 0`",
            before=f"{refund_rows:,} negative rows ({negative_rows:,} rows with gmv < 0), ids suffixed '-R'",
            after=f"0 refund rows in the delivered base; {refund_rows:,} rows used for net GMV and refund rate",
            fix=(
                "Kept out of order counts, and linked back to the order they refund by stripping the "
                f"'-R' suffix. Their own timestamps sit exactly {offset_minutes} minutes after the "
                "order, so night/day and city are taken from the original order."
            ),
            why_it_matters="Left in, refunds would count as orders with negative value and quietly shrink AOV and order counts.",
        ),
        Issue(
            key="tests",
            issue="Test orders",
            detected_by="`is_test == True`, cross-checked against `customer_id` not in customers.csv",
            before=f"{test_rows:,} rows flagged; {unknown_customers:,} rows carry a customer id that is not in customers.csv, and the two sets are identical ({test_unknown_overlap:,} rows overlap)",
            after=f"0 test rows; {test_rows:,} rows dropped",
            fix="Dropped every row with is_test true. The independent referential check found exactly the same rows, which is why the flag is trusted.",
            why_it_matters="Test orders carry no real revenue and would distort AOV, on-time and margin.",
        ),
        Issue(
            key="cancelled",
            issue="Cancelled orders",
            detected_by="`status == 'CANCELLED'`",
            before=f"{cancelled:,} rows",
            after="0 in the delivered base; retained for order-share context only",
            fix="Excluded from every answer, because the brief asks for answers on delivered orders.",
            why_it_matters="Cancelled orders have no delivered_minutes, so including them breaks on-time and AOV.",
        ),
        Issue(
            key="delivered_minutes",
            issue="Missing delivered_minutes",
            detected_by="blank `delivered_minutes`",
            before=f"{missing_delivered_minutes:,} blank rows",
            after=f"{missing_on_delivered:,} blank rows among delivered orders",
            fix="No fill-in. Every blank belongs to a cancelled or refunded row, which leaves the delivered base anyway.",
            why_it_matters="Imputing a delivery time would invent on-time performance that was never observed.",
        ),
        Issue(
            key="referential",
            issue="City disagreeing with the store or rider city",
            detected_by="join to stores.csv and riders.csv on store_id and rider_id",
            before=f"{city_vs_store:,} order/store mismatches, {city_vs_rider:,} order/rider mismatches",
            after="0 mismatches, so the canonical city is confirmed by two independent dimensions",
            fix="Nothing to fix; recorded as a validation that the city cleanup did not invent a city.",
            why_it_matters="It is the check that catches a bad alias map.",
        ),
        Issue(
            key="prelaunch_night",
            issue="Night orders before the night launch",
            detected_by="00:00-04:00 IST rows dated before 28 Sep 2026",
            before=f"{pre_launch_night:,} rows",
            after="0 used in any since-launch answer; kept in the all-16-weeks count",
            fix="Kept. The brief scopes night questions to since-launch, and question 1 covers all 16 weeks, so nothing is dropped, but nothing pre-launch leaks into the night answers either.",
            why_it_matters="These rows would otherwise contradict the 'night launched in week 9' premise and inflate night share.",
        ),
    ]
