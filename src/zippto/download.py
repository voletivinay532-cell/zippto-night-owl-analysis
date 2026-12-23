"""Fetch and unpack the Zippto Night Owl dataset."""

from __future__ import annotations

import sys
import urllib.request
import zipfile
from pathlib import Path

from . import config


def download(url: str, dest: Path, timeout: int = 120) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 1_000_000:
        print(f"      {dest} already present, skipping download")
        return dest
    print(f"      downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "zippto-night-owl-analysis/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(dest, "wb") as fh:
        while chunk := resp.read(1 << 20):
            fh.write(chunk)
    return dest


def ensure_dataset(data_dir: Path, url: str | None = None) -> Path:
    """Download and extract the dataset into ``data_dir`` if it is not there yet."""
    data_dir = Path(data_dir)
    if (data_dir / "orders.csv").exists():
        print(f"      dataset already extracted in {data_dir}")
        return data_dir
    url = url or config.DATASET_URL
    zip_path = data_dir / config.DATASET_FILENAME
    download(url, zip_path)
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(data_dir)
    required = ["orders.csv", "customers.csv", "stores.csv", "riders.csv",
                "experiment_assignment.csv", "cost_sheet.json", "cost_rider_by_hour.csv"]
    missing = [r for r in required if not (data_dir / r).exists()]
    if missing:
        raise RuntimeError(f"dataset is missing files: {missing}")
    print(f"      extracted to {data_dir}")
    return data_dir


if __name__ == "__main__":
    ensure_dataset(config.DATA_DIR)
    print("done", file=sys.stderr)
