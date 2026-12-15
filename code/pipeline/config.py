"""Settings for the Global Hits pipeline, kept in one place.

Change COUNTRIES or CHART_LIMIT here instead of editing code elsewhere.
No API keys are needed: both iTunes endpoints are public.
"""
import os
from pathlib import Path

# Repo root: this file is <root>/code/pipeline/config.py
ROOT = Path(__file__).resolve().parents[2]

# Everything the pipeline saves goes in cache/ (the course template's folder
# for program output). The GLOBAL_HITS_CACHE environment variable can point
# it somewhere else - the smoke test uses that so it never touches real data.
CACHE_DIR = Path(os.environ.get("GLOBAL_HITS_CACHE", ROOT / "cache"))

# iTunes store country codes to pull charts for.
COUNTRIES = ["us", "gb", "ca", "au", "ie", "nz", "de", "fr", "br", "mx", "jp"]
CHART_LIMIT = 50          # songs per country (feed max is 100)

CHART_URL = "https://itunes.apple.com/{country}/rss/topsongs/limit={limit}/json"
LOOKUP_URL = "https://itunes.apple.com/lookup"
LOOKUP_BATCH_SIZE = 100   # ids per lookup request
REQUEST_TIMEOUT = 15      # seconds
MAX_RETRIES = 3
PAUSE_SECONDS = 0.5       # pause between requests, to be polite to the API

# Files
RAW_DIR = CACHE_DIR / "raw"
CACHE_FILE = CACHE_DIR / "lookup_cache_en.json"
LATEST_CSV = CACHE_DIR / "charts_latest.csv"
HISTORY_CSV = CACHE_DIR / "chart_history.csv"
