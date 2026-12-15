"""
Stage 2 - several countries, flattened into one pandas table.

What changed from Stage 1:
  * Loop over a list of countries instead of hard-coding "us".
  * Pull each song's fields out of the nested {"label": ...} wrappers with a
    small function, so every song becomes one flat dict (one row).
  * Build a DataFrame per country, then pd.concat them into one table.
  * Clean types: price text -> float, release date text -> datetime,
    and add a "days_since_release" column.

Run:  python code/explore/02_multi_country.py
"""
import time

import pandas as pd
import requests

COUNTRIES = ["us", "gb", "ca", "au", "ie", "nz", "de", "fr", "br", "mx", "jp"]
LIMIT = 50


def fetch_chart(country, limit=LIMIT):
    """Download one country's top songs feed and return the list of entries."""
    url = f"https://itunes.apple.com/{country}/rss/topsongs/limit={limit}/json"
    response = requests.get(url, timeout=10)
    response.raise_for_status()  # stop on 4xx/5xx instead of failing later
    return response.json()["feed"].get("entry", [])


def dig(data, *keys):
    """Walk down nested dicts; return None if any key is missing.

    First version used entry["im:releaseDate"]["label"] directly and crashed
    with KeyError on the AU chart - some songs have no release date.
    """
    for key in keys:
        if not isinstance(data, dict) or key not in data:
            return None
        data = data[key]
    return data


def flatten_entry(entry):
    """Turn one nested feed entry into a flat dict (one row)."""
    return {
        "track_id": dig(entry, "id", "attributes", "im:id"),
        "title": dig(entry, "im:name", "label"),
        "artist": dig(entry, "im:artist", "label"),
        "album": dig(entry, "im:collection", "im:name", "label"),
        "genre": dig(entry, "category", "attributes", "label"),
        "price": dig(entry, "im:price", "attributes", "amount"),
        "currency": dig(entry, "im:price", "attributes", "currency"),
        "release_date": dig(entry, "im:releaseDate", "label"),
    }


frames = []
for country in COUNTRIES:
    try:
        entries = fetch_chart(country)
    except requests.RequestException as err:
        print(f"Skipping {country}: {err}")
        continue

    rows = [flatten_entry(e) for e in entries]   # list comprehension
    df = pd.DataFrame(rows)
    df["country"] = country.upper()
    df["rank"] = range(1, len(df) + 1)           # feed order is chart order
    frames.append(df)
    print(f"{country}: {len(df)} songs")
    time.sleep(0.5)  # be polite to the API

charts = pd.concat(frames, ignore_index=True)

# --- cleaning ---------------------------------------------------------------
charts["price"] = pd.to_numeric(charts["price"], errors="coerce")
charts["release_date"] = pd.to_datetime(charts["release_date"], utc=True).dt.tz_localize(None)
charts["days_since_release"] = (pd.Timestamp.now() - charts["release_date"]).dt.days
charts["artist"] = charts["artist"].str.strip()

print()
print(charts.dtypes)
print()
print(charts.head(10).to_string())

# Quick question: which songs chart in the most countries?
print("\nSongs charting in the most countries:")
print(
    charts.groupby(["title", "artist"])["country"]
    .nunique()
    .sort_values(ascending=False)
    .head(10)
)

charts.to_csv("cache/explore/charts_stage2.csv", index=False)
print("\nSaved cache/explore/charts_stage2.csv")
