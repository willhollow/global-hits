"""Settings for the Global Hits pipeline, kept in one place.

Change COUNTRIES or CHART_LIMIT here instead of editing code elsewhere.
No API keys are needed: both iTunes endpoints are public.
"""
from pathlib import Path

# Project root = the folder that contains the pipeline/ package.
ROOT = Path(__file__).resolve().parent.parent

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
RAW_DIR = ROOT / "data" / "raw"
CACHE_FILE = ROOT / "data" / "cache" / "lookup_cache_en.json"
PROCESSED_DIR = ROOT / "data" / "processed"
LATEST_CSV = PROCESSED_DIR / "charts_latest.csv"
HISTORY_CSV = PROCESSED_DIR / "chart_history.csv"
