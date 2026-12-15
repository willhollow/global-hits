"""LOAD: save the clean dataset for the dashboard.

* charts_latest.csv  - today's snapshot (overwritten each run)
* chart_history.csv  - every snapshot appended, one per day, so trends
                       over time build up the more often the pipeline runs
"""
import logging

import pandas as pd

from pipeline import config

log = logging.getLogger(__name__)

HISTORY_KEY = ["snapshot_date", "country", "rank"]


def save_latest(df, path=config.LATEST_CSV):
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    log.info("Saved %s (%d rows)", path.name, len(df))


def append_history(df, snapshot_date, path=config.HISTORY_CSV):
    """Add today's snapshot to the history file.

    Running twice on the same day replaces that day's rows instead of
    duplicating them (drop_duplicates keeps the newest).
    """
    snap = df.assign(snapshot_date=str(snapshot_date))
    if path.exists():
        old = pd.read_csv(path, dtype={"track_id": str})
        snap = pd.concat([old, snap], ignore_index=True)
    snap = snap.drop_duplicates(subset=HISTORY_KEY, keep="last")
    path.parent.mkdir(parents=True, exist_ok=True)
    snap.to_csv(path, index=False)
    days = snap["snapshot_date"].nunique()
    log.info("Saved %s (%d rows across %d day(s))", path.name, len(snap), days)
