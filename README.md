# Global Hits: what the world is listening to

**IST356 Final Project: Data Pipeline**

Global Hits pulls the iTunes Top Songs chart for 11 countries, adds track details from the iTunes Lookup API, and cleans everything into one dataset. A Streamlit dashboard then shows which songs are popular **everywhere** and which are only local hits. It also compares countries on how much of their chart is holiday music and how new their hits are. The audience is music fans, playlist curators and anyone curious how music taste differs across countries. Each run saves a dated snapshot, so running the pipeline daily also builds a record of how charts change over time.

## How to run it

You need Python (built and tested on 3.14) and an internet connection. No API keys are needed.

**1. Set up (once)**

Windows (PowerShell):
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

macOS / Linux:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Troubleshooting on Windows:
- *"Python was not found; run without arguments to install from the Microsoft Store"*: Windows is running its Store shortcut instead of Python. Turn off the `python.exe` aliases in **Settings → Apps → Advanced app settings → App execution aliases**, or create the venv with the full path to your Python.
- *"running scripts is disabled on this system"* when activating: skip activation and use `.venv\Scripts\python` in place of `python` in the commands below.

**2. Run the pipeline**

```bash
python -m pipeline
```

This downloads the charts, looks up track details (cached after the first run), and writes:
- `data/processed/charts_latest.csv`: today's charts, one row per country × chart position
- `data/processed/chart_history.csv`: every day's snapshot, appended
- `data/raw/charts_<date>.json`: the raw feed, kept for reference

Options: `python -m pipeline --countries us gb jp --limit 100`

**3. Open the dashboard**

```bash
streamlit run dashboard.py
```

The **Refresh data** button in the sidebar runs the pipeline again from inside the dashboard.

**4. Run the tests**

```bash
python -m pytest
```

## Data sources

| Source | What it gives | Access |
|---|---|---|
| [iTunes Top Songs RSS feed](https://itunes.apple.com/us/rss/topsongs/limit=50/json) | Each country's top songs: title, artist, album, genre, release date, chart order | Public JSON, no key. One request per country: `https://itunes.apple.com/{country}/rss/topsongs/limit={n}/json` |
| [iTunes Lookup API](https://developer.apple.com/library/archive/documentation/AudioVideo/Conceptual/iTuneSearchAPI/) | Track length, English genre name (`lang=en_us`), artist id, track link | Public JSON, no key. Up to 100 track ids per request: `https://itunes.apple.com/lookup?id=…&country=…` |

The two sources are joined on the iTunes **track id**.

## How it works

```
iTunes chart feed (x11 countries) ─┐
                                    ├─ extract.py ─> transform.py ─> load.py ─> CSVs ─> dashboard.py
iTunes Lookup API (cached) ─────────┘
```

| File | Role |
|---|---|
| `pipeline/config.py` | Countries, URLs, file paths and limits in one place |
| `pipeline/extract.py` | HTTP requests with retry and backoff for timeouts and 5xx errors; skips a country that fails; batched Lookup calls with a JSON cache |
| `pipeline/transform.py` | Flattens the nested JSON (`dig()` handles missing fields), `concat`s countries, left-`merge`s lookup details, fixes types and dates, simplifies genres with `apply`, buckets song age with `pd.cut` |
| `pipeline/load.py` | Writes the latest CSV and appends the day's snapshot to history (same-day reruns replace rather than duplicate) |
| `pipeline/__main__.py` | Runs extract → transform → load, with `argparse` options and logging |
| `dashboard.py` | Streamlit + Plotly dashboard (`st.cache_data`, filters, tabs, pivot-table heatmap) |
| `tests/test_transform.py` | 16 pytest tests for the transform functions (no network needed) |
| `explore/` | Early scripts, kept to show how the project developed (see below) |

## Development history

The project was built in stages. Each stage is a commit (`git log --oneline`), and the early work is kept in `explore/`:

1. **`explore/01_first_look.py`**: one request for the US chart, to learn the JSON structure.
2. **`explore/02_multi_country.py`**: loops over 11 countries and flattens the data with pandas. *The first version crashed with `KeyError` on the Australian chart because some songs have no release date, so I added the `dig()` helper.*
3. **`explore/03_enrich_merge.py`**: adds the Lookup API with caching and a merge. *First run: every non-English country showed 0% holiday songs because genre names are translated per store ("Musik zum Fest", "Fêtes"). Requesting `lang=en_us` fixed it. The explicit-lyrics flag was useless (the charts list clean versions), so I dropped it.*
4. **`pipeline/` + `tests/`**: the scripts refactored into modules with error handling, retries, logging and tests.
5. **`dashboard.py`**: the Streamlit dashboard.

Dead end: Apple's newer chart API (`rss.marketingtools.apple.com`) returned **504 Gateway Time-out** errors during development, so the project uses the older iTunes feed instead. The retry logic in `extract.py` exists because of this.

## Known limitations

- **One day of history so far.** Trends over time need the pipeline to run daily (for example with Windows Task Scheduler or cron).
- **iTunes sales charts aren't streaming charts.** They show what people *buy* on iTunes, which leans toward older listeners and holiday classics. Spotify or Apple Music streaming data would be more representative but needs API keys and OAuth.
- **Prices are in local currencies,** so they aren't compared across countries.
- **No explicit-lyrics analysis.** The charts list clean versions.
- **A few songs have no release date** in the feed, so they have no age group.
- **Same-day reruns with a different `--limit`** replace only the overlapping ranks in the history file.

## AI use statement

> **TODO: rewrite this section in your own words before submitting.** The course AI policy and the reflection video both expect your own account. Below is a factual starting point to edit, not to submit as-is.

I used **Claude Code (Claude Opus 5.5)** as a coding assistant throughout this project. I chose the topic (music charts), the build-it-in-stages approach and the questions to answer. Claude suggested the iTunes data sources, wrote first drafts of the code for each stage, and ran the scripts so we could inspect the output together. I reviewed each stage, made the git commits, and can explain the code in my reflection video.

Times the AI was wrong and how it was fixed:
- **Missing fields:** the first flattening code assumed every song had a release date and crashed on the Australian chart (`KeyError: 'im:releaseDate'`). It was fixed with the `dig()` helper and a regression test.
- **Translated genres:** the first genre clean-up matched the words "christmas" and "holiday" and reported 0% holiday songs in Germany, France, Brazil, Mexico and Japan. That result looked wrong, and checking the raw data showed the genre names were translated. Requesting English names from the Lookup API fixed it.
- **Over-complicated code:** a first draft of the extract step in `__main__.py` had a confusing loop with duplicated logic. It was simplified by passing `limit` through to `fetch_all_charts()`.
- **Dashboard layout:** the first dashboard's legend overlapped the chart, which only showed up when the dashboard was viewed in a browser.
