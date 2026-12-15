"""Smoke tests: do the two programs run start to finish without crashing?

* The pipeline test downloads a tiny chart (2 countries x 5 songs), so it
  needs an internet connection. It writes to a temporary folder (via the
  GLOBAL_HITS_CACHE environment variable), so it never changes cache/.
* The dashboard test uses Streamlit's AppTest to run code/dashboard.py on the
  committed cache/charts_latest.csv, with no browser needed.
"""
import os
import subprocess
import sys

import pandas as pd
from streamlit.testing.v1 import AppTest


def test_pipeline_runs(tmp_path):
    env = {**os.environ, "GLOBAL_HITS_CACHE": str(tmp_path)}
    result = subprocess.run(
        [sys.executable, "code/project.py", "--countries", "us", "gb", "--limit", "5"],
        capture_output=True, text=True, timeout=120, env=env,
    )
    assert result.returncode == 0, result.stderr

    latest = pd.read_csv(tmp_path / "charts_latest.csv")
    assert len(latest) == 10
    assert set(latest["country"]) == {"US", "GB"}
    assert (tmp_path / "chart_history.csv").exists()


def test_dashboard_runs():
    # AppTest resolves relative paths from this test file, not the current
    # folder, so give it the full path.
    app = AppTest.from_file(os.path.abspath("code/dashboard.py"), default_timeout=60).run()
    assert not app.exception
    assert app.title[0].value.endswith("Global Hits")
