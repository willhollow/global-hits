"""
Stage 3 - enrich chart rows with the iTunes Lookup API, then merge.

What changed from Stage 2:
  * Second data source: https://itunes.apple.com/lookup?id=...  gives track
    length, explicit flag and artist id that the chart feed doesn't have.
  * Caching: lookups are saved to cache/explore/lookup_cache_en.json. Re-running
    the script only calls the API for track ids it hasn't seen before.
  * Batching: the lookup endpoint accepts many comma-separated ids, so one
    request covers up to 100 tracks instead of one request per song.
  * pd.merge (left join) adds the lookup columns to every chart row.
  * Genre clean-up: "Christmas", "Christmas: Pop", "Holiday", ... -> "Holiday".

Things that went wrong on the first run (kept here as notes):
  * Holiday share was 0% in DE/FR/BR/MX/JP. The feed's genre names are
    translated per store ("Musik zum Fest", "Fêtes", "Época festiva"), so my
    "christmas"/"holiday" check never matched. Fix: ask the lookup API for
    lang=en_us and use its English primaryGenreName instead.
  * % explicit was 0 for every country: 357 of 358 tracks are "notExplicit"
    and one is "cleaned" - the charts list clean versions. Column dropped.

Run:  python code/explore/03_enrich_merge.py   (after 02_multi_country.py)
"""
import json
import os
import time

import pandas as pd
import requests

CHARTS_CSV = "cache/explore/charts_stage2.csv"
CACHE_FILE = "cache/explore/lookup_cache_en.json"  # v2: English genres
OUTPUT_CSV = "cache/explore/charts_stage3.csv"
BATCH_SIZE = 100


# --- cache helpers ------------------------------------------------------------
def load_cache(path):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_cache(cache, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=1)


# --- API ----------------------------------------------------------------------
def lookup_tracks(track_ids, country):
    """Look up a batch of track ids in one country's store.

    Returns {track_id: result_dict}. Ids the store doesn't know are simply
    missing from the result.
    """
    url = "https://itunes.apple.com/lookup"
    params = {"id": ",".join(track_ids), "country": country, "entity": "song", "lang": "en_us"}
    response = requests.get(url, params=params, timeout=15)
    response.raise_for_status()
    results = response.json().get("results", [])
    return {str(r["trackId"]): r for r in results if r.get("wrapperType") == "track"}


def chunks(items, size):
    """Yield successive slices of `items` of length `size`."""
    for i in range(0, len(items), size):
        yield items[i:i + size]


# --- 1. load Stage 2 output -----------------------------------------------------
# dtype=str keeps track_id as text so ids like "0123" or huge numbers stay exact.
charts = pd.read_csv(CHARTS_CSV, dtype={"track_id": str})
print("Chart rows:", len(charts))

# --- 2. look up every track id not already cached -------------------------------
# A track id belongs to the store it charted in (a JP-only song may not exist
# in the US store), so look ids up per country.
cache = load_cache(CACHE_FILE)
ids_by_country = charts.groupby("country")["track_id"].unique()

api_calls = 0
for country, ids in ids_by_country.items():
    todo = [tid for tid in ids if tid not in cache]
    for batch in chunks(todo, BATCH_SIZE):
        try:
            found = lookup_tracks(batch, country.lower())
        except requests.RequestException as err:
            print(f"Lookup failed for {country}: {err}")
            continue
        api_calls += 1
        for tid in batch:
            # Store None for "not found" so we don't ask again next run.
            cache[tid] = found.get(tid)
        time.sleep(0.5)

save_cache(cache, CACHE_FILE)
print(f"API calls this run: {api_calls}   cached ids: {len(cache)}")

# --- 3. cache -> DataFrame ------------------------------------------------------
lookup_rows = [
    {
        "track_id": tid,
        "duration_sec": r.get("trackTimeMillis", 0) / 1000 if r.get("trackTimeMillis") else None,
        "genre_en": r.get("primaryGenreName"),
        "artist_id": r.get("artistId"),
        "track_url": r.get("trackViewUrl"),
    }
    for tid, r in cache.items()
    if r is not None
]
lookup = pd.DataFrame(lookup_rows)

# --- 4. merge -------------------------------------------------------------------
# Left join: keep every chart row even if the lookup missed it.
# indicator=True adds a _merge column so we can see how many matched.
enriched = charts.merge(lookup, on="track_id", how="left", indicator=True)
print("\nMerge result:")
print(enriched["_merge"].value_counts())
enriched = enriched.drop(columns="_merge")

# --- 5. genre clean-up ----------------------------------------------------------
def simplify_genre(genre):
    """Collapse holiday variants into one label; leave other genres alone."""
    if not isinstance(genre, str):
        return "Unknown"
    if "christmas" in genre.lower() or "holiday" in genre.lower():
        return "Holiday"
    return genre


# Prefer the English lookup genre; fall back to the feed genre if missing.
enriched["genre_en"] = enriched["genre_en"].fillna(enriched["genre"])
enriched["genre_clean"] = enriched["genre_en"].apply(simplify_genre)
enriched["duration_min"] = (enriched["duration_sec"] / 60).round(2)

print("\nGenres before -> after clean-up:")
print(enriched["genre"].nunique(), "(feed, mixed languages) ->",
      enriched["genre_clean"].nunique(), "(English, holiday merged)")

print("\nHoliday share of each country's chart:")
holiday_share = (
    enriched.assign(is_holiday=enriched["genre_clean"] == "Holiday")
    .groupby("country")["is_holiday"]
    .mean()
    .mul(100)
    .round(1)
    .sort_values(ascending=False)
)
print(holiday_share)

print("\nAverage song length (min) by country:")
print(
    enriched.groupby("country")
    .agg(avg_minutes=("duration_min", "mean"), songs=("track_id", "count"))
    .round(2)
)

enriched.to_csv(OUTPUT_CSV, index=False)
print(f"\nSaved {OUTPUT_CSV}  ({len(enriched)} rows, {enriched.shape[1]} columns)")
