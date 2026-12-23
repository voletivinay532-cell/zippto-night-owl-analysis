import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from zippto.cleaning import build_clean_data  # noqa: E402
from zippto.io import load_dataset  # noqa: E402

SAMPLE = ROOT / "data" / "sample"


@pytest.fixture(scope="session")
def dataset():
    return load_dataset(SAMPLE)


@pytest.fixture(scope="session")
def clean(dataset):
    return build_clean_data(dataset)
