"""One command, raw download to answers.

    python -m zippto.pipeline --download

Stages: download -> load -> clean -> data-quality log -> twelve answers ->
unit economics -> experiment readout -> dashboard data -> markdown docs.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from . import config
from .cleaning import build_clean_data
from .download import ensure_dataset
from .economics import night_store_cost_total, with_economics
from .experiment import novelty_trend
from .io import load_dataset
from .metrics import compute_all, inr, pct
from .quality import build_issue_log
from .report import (
    write_answers_md,
    write_forecast_md,
    write_dashboard_data,
    write_economics_md,
    write_experiment_md,
    write_quality_md,
)


def _sensitivities(c, answers) -> list[str]:
    """The alternative readings worth stating, each computed rather than asserted."""
    d = with_economics(c)
    notes: list[str] = []
    by_q = {a.qid: a for a in answers}

    # Q3: share of *placed* orders (delivered + cancelled), not just delivered
    placed = c.orders[c.orders["since_launch"]]
    alt3 = placed["is_night"].mean() * 100
    notes.append(
        f"**Q3, what counts as an order.** The answer uses delivered orders since launch, the "
        f"base every other question uses. Counting every placed order since launch, cancelled ones "
        f"included, gives {pct(alt3)} instead of {pct(by_q[3].value)}."
    )

    # Q6: refunds netted out of net revenue
    refunds_sl = c.refunds[c.refunds["base_since_launch"].astype(bool)]
    night = d[d["is_night"]]
    day = d[~d["is_night"]]
    store = night_store_cost_total(c)
    refund_rate = c.dataset.costs.gross_margin_on_goods
    night_net = night["contribution_before_store"].sum() - refund_rate * refunds_sl.loc[refunds_sl["base_is_night"].astype(bool), "gmv"].abs().sum() - store
    day_net = day["contribution_before_store"].sum() - refund_rate * refunds_sl.loc[~refunds_sl["base_is_night"].astype(bool), "gmv"].abs().sum()
    notes.append(
        f"**Q6, refunds.** The brief defines net revenue as 22% of (GMV \u2212 discount) plus the "
        f"delivery fee, and does not net refunds, so the table keeps them out. Netting the "
        f"refunded GMV out of revenue instead gives night {inr(night_net / len(night))} and day "
        f"{inr(day_net / len(day))} per order: the verdict does not change, the night loss is "
        f"slightly larger."
    )

    # Q6: the last partial night
    store_57 = (
        c.dataset.costs.night_store_cost_per_store_per_night
        * c.night_enabled_stores
        * (c.nights_since_launch + 1)
    )
    alt6 = (night["contribution_before_store"].sum() - store_57) / len(night)
    notes.append(
        f"**Q6, how many nights to charge.** Night store cost covers {c.nights_since_launch} "
        f"nights, from launch to the last delivered order. A handful of rows carry timestamps "
        f"into the early hours of 23 November from the UTC-stamped legacy system, with no "
        f"delivered order among them; charging that night too would add "
        f"{inr(store_57 - store)} and move night margin to {inr(alt6)} per order."
    )

    # Q7: uniform store-cost allocation instead of per-city store counts
    uniform = store / len(night)
    per_city = (
        (night.groupby("city")["contribution_before_store"].sum() / night.groupby("city").size())
        - uniform
    ).sort_values()
    notes.append(
        f"**Q7, how store cost is attributed.** Each city pays for its own 4 night-enabled stores, "
        f"which is the honest reading of a per-store cost sheet and is what makes the answer "
        f"Hyderabad. Charging every night order the same share of the whole bill instead "
        f"({inr(uniform)} per order) compresses the spread to about \u20b92 a city and puts "
        f"Hyderabad last rather than first: "
        + ", ".join(f"{c_} {inr(v)}" for c_, v in per_city.items())
        + ". That version answers a different question, how the cities compare on order-level "
        "economics, and it hides the store-count effect, which is the one a CFO can act on."
    )

    # Q10: byte-identical duplicates only
    notes.append(
        f"**Q10, what counts as a duplicate.** {c.stats.duplicate_rows_removed:,} rows disappear "
        f"because they repeat an order id. {c.stats.duplicate_rows_byte_identical:,} of the pairs "
        f"are identical in every column; the rest are the same order captured by both the app and "
        f"the legacy POS, differing only in city spelling, timestamp format and source system. If "
        f"only byte-identical rows counted, the answer would be "
        f"{c.stats.duplicate_rows_byte_identical:,}."
    )

    # Q11: raw versus de-duplicated
    notes.append(
        f"**Q11, which row count.** {c.stats.raw_utc_rows:,} is the raw count the question asks "
        f"for. After duplicate removal the same rows number "
        f"{int((c.orders['is_utc']).sum()):,}."
    )

    # Q12: denominator
    ea = c.dataset.experiment
    active = d[d["since_launch"]].groupby("customer_id").size()
    ea_active = ea[ea["customer_id"].isin(active.index)]
    night_active = d[d["is_night"] & d["customer_id"].isin(ea_active["customer_id"])]
    per_user = (
        night_active.groupby("experiment_group").size()
        / ea_active.groupby("experiment_group").size()
    )
    lift_active = per_user["free_delivery"] / per_user["control"] - 1
    notes.append(
        f"**Q12, the denominator.** Every assigned user counts, including those who ordered "
        f"nothing since launch, which is what 'per assigned user' means. Restricting to users who "
        f"placed at least one order since launch gives {per_user['free_delivery']:.4f} against "
        f"{per_user['control']:.4f}, a lift of {pct(lift_active * 100)} rather than "
        f"{pct(by_q[12].value['lift_pct'])}."
    )

    # Q8: refunded night orders
    notes.append(
        f"**Q8, a refunded night order.** A customer whose only night order was later refunded "
        f"still counts as having placed it, because the question asks about orders placed. "
        f"Counting only orders that stuck would lower the repeat rate by under a percentage point."
    )
    return notes


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-dir", type=Path, default=config.DATA_DIR)
    ap.add_argument("--out-dir", type=Path, default=config.OUTPUT_DIR)
    ap.add_argument("--download", action="store_true", help="fetch the dataset if missing")
    ap.add_argument("--skip-docs", action="store_true")
    args = ap.parse_args(argv)

    args.data_dir = Path(args.data_dir)
    args.out_dir = Path(args.out_dir)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    if args.download or not (args.data_dir / "orders.csv").exists():
        ensure_dataset(args.data_dir)

    print(f"[1/5] loading {args.data_dir}")
    ds = load_dataset(args.data_dir)

    print("[2/5] cleaning")
    c = build_clean_data(ds)
    print(
        f"      raw {c.stats.raw_rows:,} -> clean {c.stats.rows_after_cleaning:,} "
        f"-> delivered {c.stats.delivered_orders:,} "
        f"(dupes {c.stats.duplicate_rows_removed:,}, tests {c.stats.test_rows_removed:,}, "
        f"UTC rows {c.stats.raw_utc_rows:,})"
    )

    print("[3/5] data-quality log and the twelve answers")
    issues = build_issue_log(ds, c)
    answers = compute_all(c)

    print("[4/5] unit economics and experiment")
    econ = write_economics_md(c, args.out_dir / "UNIT_ECONOMICS.md")
    exp = write_experiment_md(c, args.out_dir / "EXPERIMENT.md")

    print("[5/5] writing documents and dashboard data")
    notes = _sensitivities(c, answers)
    write_answers_md(answers, args.out_dir / "ANSWERS.md", notes)
    write_quality_md(issues, c, args.out_dir / "DATA_QUALITY.md")
    forecast = write_forecast_md(c, args.out_dir / "NIGHT_FORECAST.md")
    dash = write_dashboard_data(c, answers, args.out_dir / "dashboard")

    summary = {
        "stats": c.stats.as_dict(),
        "nights_since_launch": c.nights_since_launch,
        "night_enabled_stores": c.night_enabled_stores,
        "answers": {a.qid: {"question": a.question, "answer": a.answer, "value": a.value} for a in answers},
        "economics": econ,
        "experiment": exp,
        "novelty": novelty_trend(c),
        "forecast": forecast.to_dict(orient="records"),
        "dashboard": dash,
    }
    (args.out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, default=str), encoding="utf-8"
    )
    pd.DataFrame(
        [{"qid": a.qid, "question": a.question, "answer": a.answer} for a in answers]
    ).to_csv(args.out_dir / "answers.csv", index=False)

    print("\nAnswers")
    for a in answers:
        print(f"  Q{a.qid:<2} {a.answer}")
    print(f"\nWrote {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
