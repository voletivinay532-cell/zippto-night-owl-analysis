import json
from pathlib import Path

import pandas as pd

from zippto.pipeline import main

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample"


def test_pipeline_runs_end_to_end_on_the_sample(tmp_path):
    assert main(["--data-dir", str(SAMPLE), "--out-dir", str(tmp_path)]) == 0

    for name in ("ANSWERS.md", "DATA_QUALITY.md", "UNIT_ECONOMICS.md", "EXPERIMENT.md",
                 "NIGHT_FORECAST.md", "answers.csv", "summary.json"):
        assert (tmp_path / name).exists(), name

    answers_md = (tmp_path / "ANSWERS.md").read_text()
    for qid in range(1, 13):
        assert f"| {qid} |" in answers_md

    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["stats"]["raw_rows"] > 0
    assert len(summary["answers"]) == 12

    frame = pd.read_csv(tmp_path / "dashboard" / "orders.csv.gz")
    assert {"is_night", "hour_band", "week", "contribution_before_store"} <= set(frame.columns)
    assert frame["status"].isin(["DELIVERED", "REFUNDED"]).all()
