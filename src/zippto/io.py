"""Reading the raw dataset: orders, dimensions and the cost sheet."""

from __future__ import annotations

import json
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from . import config

ORDERS_DTYPES = {c: "string" for c in [
    "order_id", "customer_id", "store_id", "rider_id", "city", "created_at",
    "source_system", "status", "promo_code", "is_test",
]}


@dataclass
class Costs:
    """The cost sheet, as supplied in cost_sheet.json + cost_rider_by_hour.csv."""

    gross_margin_on_goods: float
    packaging_cost_per_order: float
    night_store_cost_per_store_per_night: float
    rider_cost_by_hour: dict[int, float]

    def rider_cost(self, hour: int) -> float:
        return float(self.rider_cost_by_hour[int(hour)])


@dataclass
class Dataset:
    orders: pd.DataFrame
    customers: pd.DataFrame
    stores: pd.DataFrame
    riders: pd.DataFrame
    experiment: pd.DataFrame
    costs: Costs


def extract_zip(zip_path: Path, data_dir: Path) -> Path:
    """Unpack the dataset zip into ``data_dir`` (idempotent)."""
    data_dir.mkdir(parents=True, exist_ok=True)
    if (data_dir / "orders.csv").exists():
        return data_dir
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(data_dir)
    return data_dir


def _read_csv(path: Path, **kwargs) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Run `python -m zippto.pipeline --download` "
            "or point --data-dir at a directory holding the dataset."
        )
    return pd.read_csv(path, keep_default_na=False, **kwargs)


def load_costs(data_dir: Path) -> Costs:
    with open(data_dir / "cost_sheet.json", encoding="utf-8") as fh:
        sheet = json.load(fh)
    rider = _read_csv(data_dir / "cost_rider_by_hour.csv")
    return Costs(
        gross_margin_on_goods=float(sheet["gross_margin_on_goods"]),
        packaging_cost_per_order=float(sheet["packaging_cost_per_order"]),
        night_store_cost_per_store_per_night=float(
            sheet["night_store_cost_per_store_per_night_inr"]
        ),
        rider_cost_by_hour=dict(
            zip(rider["hour"].astype(int), rider["rider_cost_per_order"].astype(float))
        ),
    )


def load_dataset(data_dir: Path | None = None) -> Dataset:
    """Load every file the analysis needs from ``data_dir``."""
    data_dir = Path(data_dir or config.DATA_DIR)
    orders = _read_csv(data_dir / "orders.csv", dtype=ORDERS_DTYPES)
    customers = _read_csv(data_dir / "customers.csv", dtype={"customer_id": "string"})
    stores = _read_csv(data_dir / "stores.csv")
    riders = _read_csv(data_dir / "riders.csv")
    experiment = _read_csv(
        data_dir / "experiment_assignment.csv", dtype={"customer_id": "string"}
    )
    stores["night_enabled"] = (
        stores["night_enabled"].astype(str).str.strip().str.lower().eq("true")
    )
    return Dataset(
        orders=orders,
        customers=customers,
        stores=stores,
        riders=riders,
        experiment=experiment,
        costs=load_costs(data_dir),
    )
