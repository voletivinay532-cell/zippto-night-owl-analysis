import math
from pathlib import Path

import pandas as pd
import pytest

from zippto.economics import ladder_by_segment, night_store_cost_total, with_economics
from zippto.experiment import experiment_effects, novelty_by_week
from zippto.metrics import compute_all

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample"


@pytest.fixture(scope="module")
def answers(clean):
    return {a.qid: a for a in compute_all(clean)}


def test_all_twelve_questions_answered(answers):
    assert sorted(answers) == list(range(1, 13))
    for a in answers.values():
        assert a.answer
        assert a.query


def test_q1_matches_the_delivered_base(clean, answers):
    assert answers[1].value == len(clean.delivered)


def test_q3_is_a_percentage_of_since_launch_orders(clean, answers):
    d = clean.delivered[clean.delivered["since_launch"]]
    assert answers[3].value == pytest.approx(d["is_night"].mean() * 100, rel=1e-6)


def test_q10_and_q11_are_raw_counts(clean, answers):
    raw = clean.dataset.orders
    assert answers[10].value["duplicate_rows_removed"] == int(
        raw.duplicated(subset=["order_id"]).sum()
    )
    assert answers[11].value == int(raw["created_at"].str.endswith("Z").sum())


def test_ladder_adds_up(clean):
    seg = ladder_by_segment(with_economics(clean), clean).set_index("slice")
    for label in seg.index:
        row = seg.loc[label]
        expected = (
            row["net_revenue_per_order"] - row["rider_per_order"]
            - row["packaging_per_order"] - row["store_per_order"]
        )
        assert row["contribution_per_order"] == pytest.approx(expected, abs=0.01)


def test_night_store_cost_identity(clean):
    expected = (
        clean.dataset.costs.night_store_cost_per_store_per_night
        * clean.night_enabled_stores
        * clean.nights_since_launch
    )
    assert night_store_cost_total(clean) == pytest.approx(expected)
    assert clean.night_enabled_stores == 16


def test_q7_city_is_the_worst_of_the_city_table(answers):
    table = answers[7].table
    assert answers[7].value["city"] == table.iloc[0]["city"]
    assert table.iloc[0]["per_night_order"] == min(table["per_night_order"])


def test_q12_frequency_matches_orders_over_users(clean, answers):
    d = with_economics(clean)
    night = d[d["is_night"]]
    users = clean.dataset.experiment.groupby("experiment_group").size()
    orders = night.groupby("experiment_group").size()
    per_user = orders / users
    assert answers[12].value["free_delivery_per_user"] == pytest.approx(
        per_user["free_delivery"], abs=1e-4
    )
    assert answers[12].value["control_per_user"] == pytest.approx(
        per_user["control"], abs=1e-4
    )


def test_experiment_effects_are_finite_and_ordered(clean):
    eff = experiment_effects(clean)
    for key in ("conversion", "frequency", "aov", "margin_per_user"):
        r = eff[key]
        assert math.isfinite(r["diff"])
        assert r["diff_ci"][0] <= r["diff"] <= r["diff_ci"][1]
        assert 0 <= r["p_value"] <= 1
    assert 0 <= eff["conversion"]["free"] <= 1


def test_novelty_weeks_only_cover_since_launch(clean):
    weeks = novelty_by_week(clean)
    assert weeks["week"].min() >= 9
    assert (weeks["free_orders"] > 0).all()
