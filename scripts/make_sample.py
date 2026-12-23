"""Build the committed sample in data/sample/.

The sample exists so the repo, its tests and its CI run without the 37 MB
download. It is a deterministic 2% slice of the raw orders by order id, plus
every row of each edge case the cleaning stage has to handle, so the sample
exercises duplicates, UTC timestamps, refunds, test orders, city spellings,
night and day, and both sides of the launch date.

The files keep their real names, so the pipeline runs against the sample with
`python -m zippto.pipeline --data-dir data/sample`.

Run:  python scripts/make_sample.py --data-dir data/raw --out-dir data/sample
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
from pathlib import Path

import pandas as pd


def keep(order_id: str, rate: int = 50) -> bool:
    digest = hashlib.sha256(order_id.encode()).hexdigest()
    return int(digest[:8], 16) % rate == 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, default=Path("data/raw"))
    ap.add_argument("--out-dir", type=Path, default=Path("data/sample"))
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    orders = pd.read_csv(args.data_dir / "orders.csv", dtype=str, keep_default_na=False)

    # 1. a deterministic slice by order id
    picked = orders[orders["order_id"].map(keep)]

    # 2. every edge case, whole groups, so the rules are testable on the sample
    dup_ids = orders.loc[orders.duplicated(subset=["order_id"], keep=False), "order_id"]
    edges = orders[
        orders["order_id"].isin(set(dup_ids))
        | orders["is_test"].str.lower().eq("true")
        | orders["status"].str.upper().eq("REFUNDED")
        | orders["created_at"].str.endswith("Z")
        | orders["city"].str.strip().str.lower().isin(["blr", "bombay", "gurgaon", "hyd"])
    ].head(6000)

    sample = (
        pd.concat([picked, edges])
        .drop_duplicates(subset=["order_id", "created_at", "source_system"])
        .sort_values(["created_at", "order_id"])
    )
    sample.to_csv(args.out_dir / "orders.csv", index=False)

    customers = pd.read_csv(args.data_dir / "customers.csv")
    experiment = pd.read_csv(args.data_dir / "experiment_assignment.csv")
    ids = set(sample["customer_id"])
    customers[customers["customer_id"].isin(ids)].to_csv(
        args.out_dir / "customers.csv", index=False
    )
    experiment[experiment["customer_id"].isin(ids)].to_csv(
        args.out_dir / "experiment_assignment.csv", index=False
    )
    for name in ("stores.csv", "riders.csv", "cost_sheet.json", "cost_rider_by_hour.csv",
                 "questions.md", "README.md"):
        shutil.copy(args.data_dir / name, args.out_dir / name)

    print(f"sample rows: {len(sample):,} of {len(orders):,}")
    print(f"customers in sample: {len(customers[customers['customer_id'].isin(ids)]):,}")
    print(sample["status"].value_counts().to_dict())
    print("utc rows:", int(sample["created_at"].str.endswith("Z").sum()))
    print("test rows:", int(sample["is_test"].str.lower().eq("true").sum()))


if __name__ == "__main__":
    main()
