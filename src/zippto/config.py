"""Constants and paths used by every stage of the pipeline.

Nothing in here encodes an answer. Every number in ANSWERS.md is computed
from the downloaded data by the code in this package.
"""

from __future__ import annotations

from pathlib import Path

# ---------------------------------------------------------------- locations
REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data" / "raw"
SAMPLE_DIR = REPO_ROOT / "data" / "sample"
OUTPUT_DIR = REPO_ROOT / "outputs"
DASHBOARD_DIR = OUTPUT_DIR / "dashboard"

DATASET_URL = (
    "https://d2ufls9ug2ki79.cloudfront.net/uploaded/"
    "1797833337810-zippto_night_owl_v1.1.zip"
)
DATASET_FILENAME = "zippto_night_owl_v1.1.zip"

# ------------------------------------------------------------- definitions
# "Night = orders placed between 00:00 and 04:00 IST. Everything else is day."
NIGHT_START_HOUR = 0
NIGHT_END_HOUR = 4  # exclusive: hours 00, 01, 02, 03

# "Since launch = orders placed on or after 28 September 2026, 00:00 IST."
LAUNCH_DATE = "2026-09-28 00:00:00"

IST_OFFSET = "5h30min"  # legacy_pos rows are stamped in UTC

# City spellings found in the raw file, mapped to one canonical name each.
CITY_ALIASES = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}

# Statuses in the raw file.
STATUS_DELIVERED = "DELIVERED"
STATUS_REFUNDED = "REFUNDED"
STATUS_CANCELLED = "CANCELLED"

# Refund rows carry the original order id with this suffix.
REFUND_SUFFIX = "-R"

# Cost sheet fallbacks. The pipeline reads the real values from
# cost_sheet.json and cost_rider_by_hour.csv; these are only used by tests.
DEFAULT_COSTS = {
    "gross_margin_on_goods": 0.22,
    "packaging_cost_per_order": 7.0,
    "night_store_cost_per_store_per_night_inr": 2300.0,
}
