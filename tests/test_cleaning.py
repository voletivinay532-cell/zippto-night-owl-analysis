import pandas as pd
import pytest

from zippto import config
from zippto.cleaning import canonical_city, parse_timestamps, remove_duplicates


def frame(**kwargs):
    base = {
        "order_id": ["O1"], "customer_id": ["C1"], "store_id": ["S1"], "rider_id": ["R1"],
        "city": ["Bengaluru"], "created_at": ["2026-09-01 10:00:00"],
        "source_system": ["app"], "status": ["DELIVERED"], "gmv": ["100.0"],
        "discount": ["0.0"], "delivery_fee": ["15.0"], "promo_code": [""],
        "promised_minutes": ["10"], "delivered_minutes": ["9.0"], "is_test": ["False"],
    }
    base.update(kwargs)
    length = max(len(v) for v in base.values())
    return pd.DataFrame({k: (v * length if len(v) == 1 else v) for k, v in base.items()})


def test_utc_rows_are_shifted_to_ist():
    df = parse_timestamps(
        frame(order_id=["A", "B"],
              created_at=["2026-08-24T13:17:47Z", "2026-11-10 18:02:19"],
              source_system=["legacy_pos", "app"])
    )
    assert df["is_utc"].tolist() == [True, False]
    assert str(df["ts_ist"].iloc[0]) == "2026-08-24 18:47:47"
    assert str(df["ts_ist"].iloc[1]) == "2026-11-10 18:02:19"


def test_night_window_is_half_open_at_four_am():
    df = parse_timestamps(
        frame(order_id=["N0", "N3", "D4", "D23"],
              created_at=["2026-09-29 00:00:00", "2026-09-29 03:59:59",
                          "2026-09-29 04:00:00", "2026-09-29 23:59:59"])
    )
    df["is_night"] = df["ts_ist"].dt.hour.between(
        config.NIGHT_START_HOUR, config.NIGHT_END_HOUR - 1
    )
    assert df["is_night"].tolist() == [True, True, False, False]


def test_since_launch_boundary():
    df = parse_timestamps(
        frame(order_id=["A", "B"], created_at=["2026-09-27 23:59:59", "2026-09-28 00:00:00"])
    )
    assert (df["ts_ist"] >= pd.Timestamp(config.LAUNCH_DATE)).tolist() == [False, True]


def test_city_aliases_collapse_to_four_cities():
    raw = pd.Series(["BLR", "Bangalore", "bengaluru", "Bengaluru", "Bombay", "mumbai",
                     "Mumbai", "Gurgaon", "gurugram", "Gurugram", "Hyd", "hyderabad",
                     "Hyderabad"])
    assert set(canonical_city(raw)) == {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}


def test_duplicates_keep_the_ist_row():
    df = parse_timestamps(
        frame(order_id=["O1", "O1"], city=["Mumbai", "mumbai"],
              created_at=["2026-08-03T01:39:24Z", "2026-08-03 07:09:24"],
              source_system=["legacy_pos", "app"])
    )
    deduped, stats = remove_duplicates(df)
    assert len(deduped) == 1
    assert stats["removed"] == 1
    assert deduped.iloc[0]["source_system"] == "app"
    assert deduped.iloc[0]["ts_ist"] == pd.Timestamp("2026-08-03 07:09:24")


def test_refund_night_flag_comes_from_the_order(clean):
    linked = clean.refunds.dropna(subset=["base_is_night"])
    assert not linked.empty
    night_refunds = linked[linked["base_is_night"].astype(bool)]
    assert not night_refunds.empty
    # the refund row is stamped six hours after the order, so a night order's
    # refund must still be classified as night
    assert (night_refunds["ts_ist"].dt.hour >= 6).all()


def test_clean_base_is_delivered_only(clean):
    assert (clean.delivered["status"] == "DELIVERED").all()
    assert clean.delivered["order_id"].is_unique
    assert not clean.delivered["is_test"].astype(str).str.lower().eq("true").any()
    assert set(clean.delivered["city"]) <= {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}


def test_no_timestamp_left_unconverted(clean):
    assert clean.orders["ts_ist"].dt.tz is None
    assert clean.orders["ts_ist"].notna().all()
