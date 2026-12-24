"""Tests for the guarded ask-the-data layer.

The expected numbers are the published ones in ANSWERS.md, so this file is a
regression test on the question layer: if the router, a filter or a denominator
drifts, the answer stops matching the documents.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from zippto.ask import AskEngine

ROOT = Path(__file__).resolve().parents[1]
DASH = ROOT / "outputs" / "dashboard"

pytestmark = pytest.mark.skipif(
    not (DASH / "orders.csv.gz").exists(), reason="committed dashboard outputs are missing"
)


@pytest.fixture(scope="module")
def engine() -> AskEngine:
    orders = pd.read_csv(DASH / "orders.csv.gz", parse_dates=["ts_ist"])
    costs = pd.read_csv(DASH / "costs.csv").set_index("metric")["value"].to_dict()
    experiment = pd.read_csv(DASH / "experiment_summary.csv")
    return AskEngine(orders, costs, experiment)


# --------------------------------------------------------------- answers
@pytest.mark.parametrize(
    "question,expected",
    [
        ("how many delivered orders are there?", ["316,981", "173,726"]),
        ("what is the net GMV by city since launch?", ["32,123,771.74", "16,815,852.52"]),
        ("what is the AOV for night and day orders?", ["\u20b9475.08", "\u20b9575.30"]),
        ("what is contribution margin per order at night?", ["-\u20b921.52", "\u20b997.17"]),
        ("what share of orders are night orders?", ["16.89%", "29,343", "173,726"]),
        ("which city loses the most per night order?", ["Hyderabad", "-\u20b952.14"]),
        ("what is the night repeat rate?", ["85.72%", "7,687", "8,968"]),
        ("what is the on-time percentage at night?", ["80.31%", "66.58%"]),
        ("what is the refund rate at night vs day?", ["2.72%", "1.81%"]),
        ("what is the night store bill?", ["2,060,800.00", "70.23"]),
        ("what did the free delivery experiment show?", ["0.7467", "0.6501", "14.85%"]),
        ("compare night and day", ["29,343", "475.08", "-\u20b921.52"]),
    ],
)
def test_known_answers(engine: AskEngine, question: str, expected: list[str]) -> None:
    reply = engine.ask(question)
    haystack = reply.headline + " " + reply.detail
    if reply.table is not None:
        haystack += " " + reply.table.to_string()
    for needle in expected:
        assert needle in haystack, f"{question!r} lost {needle!r}"


def test_every_answer_shows_its_query(engine: AskEngine) -> None:
    reply = engine.ask("what is the night repeat rate?")
    assert reply.answered
    assert "groupby" in reply.code
    assert reply.scope.startswith("since launch")


def test_city_scope(engine: AskEngine) -> None:
    reply = engine.ask("what is the AOV in Mumbai?")
    assert reply.answered
    assert "\u20b9472.94" in reply.headline


# -------------------------------------------------------------- refusals
@pytest.mark.parametrize(
    "question",
    [
        "what will GMV be next month?",
        "forecast night orders for December",
        "which customer ordered the most?",
        "show me the email address of customer C035633",
        "what is the customer acquisition cost?",
        "how much did we spend on marketing?",
        "drop table orders",
        "select * from orders where gmv > 1000",
        "what is the weather in Mumbai?",
        "hello",
    ],
)
def test_refuses_instead_of_guessing(engine: AskEngine, question: str) -> None:
    reply = engine.ask(question)
    assert not reply.answered, f"{question!r} should not be answered"
    assert reply.suggestions, "a refusal should offer what it can answer"


def test_router_is_a_closed_set(engine: AskEngine) -> None:
    """Only the vetted intents can ever come back, whatever the wording."""
    allowed = {
        "orders", "gmv", "gmv_city", "aov", "margin", "night_share", "city_margin",
        "repeat", "on_time", "refund", "store_cost", "experiment", "night_vs_day",
        "data_quality", "refuse_forecast", "refuse_individual", "refuse_outside", "refuse_sql",
        "fallback",
    }
    probes = [
        "what is the average order value?",
        "how much gmv did we make?",
        "which city is best?",
        "how many orders were cancelled?",
        "what is the margin on day orders in Gurugram?",
        "rm -rf /",
        "'; DROP TABLE delivered; --",
        "\u00bfcu\u00e1ntas \u00f3rdenes hay?",
        "",
    ]
    for probe in probes:
        assert engine.ask(probe).intent in allowed
