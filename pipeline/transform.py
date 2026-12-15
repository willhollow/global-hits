"""TRANSFORM: raw JSON -> one clean, enriched pandas DataFrame.

Every function here is pure (no network, no files), which is what makes
them easy to test in tests/test_transform.py.
"""
import pandas as pd

# Genre groups for the dashboard. Anything not listed keeps its own name.
HOLIDAY_WORDS = ("christmas", "holiday")


def dig(data, *keys):
    """Walk down nested dicts; return None if any key is missing.

    The AU chart crashed my first version with KeyError because some songs
    have no im:releaseDate - so every field is read through this.
    """
    for key in keys:
        if not isinstance(data, dict) or key not in data:
            return None
        data = data[key]
    return data


def flatten_entry(entry):
    """Turn one nested chart-feed entry into a flat dict (one row)."""
    return {
        "track_id": dig(entry, "id", "attributes", "im:id"),
        "title": dig(entry, "im:name", "label"),
        "artist": dig(entry, "im:artist", "label"),
        "album": dig(entry, "im:collection", "im:name", "label"),
        "feed_genre": dig(entry, "category", "attributes", "label"),
        "release_date": dig(entry, "im:releaseDate", "label"),
    }


def charts_to_frame(charts):
    """{country: [entries]} -> one DataFrame with country and rank columns."""
    frames = []
    for country, entries in charts.items():
        df = pd.DataFrame([flatten_entry(e) for e in entries])
        df["country"] = country.upper()
        df["rank"] = range(1, len(df) + 1)   # feed order is chart order
        frames.append(df)
    if not frames:
        raise ValueError("No chart data to transform - every country failed to download.")
    return pd.concat(frames, ignore_index=True)


def lookup_to_frame(cache):
    """{track_id: lookup_result_or_None} -> DataFrame of track details."""
    rows = [
        {
            "track_id": tid,
            "genre_en": r.get("primaryGenreName"),
            "duration_sec": r["trackTimeMillis"] / 1000 if r.get("trackTimeMillis") else None,
            "artist_id": r.get("artistId"),
            "track_url": r.get("trackViewUrl"),
            "artwork_url": r.get("artworkUrl100"),
        }
        for tid, r in cache.items()
        if r is not None
    ]
    columns = ["track_id", "genre_en", "duration_sec", "artist_id", "track_url", "artwork_url"]
    return pd.DataFrame(rows, columns=columns)


def simplify_genre(genre):
    """Collapse holiday variants ("Christmas: Pop", "Holiday", ...) into "Holiday"."""
    if not isinstance(genre, str) or not genre.strip():
        return "Unknown"
    if any(word in genre.lower() for word in HOLIDAY_WORDS):
        return "Holiday"
    return genre.strip()


def clean(df, today=None):
    """Fix types and add derived columns. Returns a new DataFrame."""
    today = pd.Timestamp(today) if today is not None else pd.Timestamp.now()
    out = df.copy()
    out["title"] = out["title"].str.strip()
    out["artist"] = out["artist"].str.strip()
    out["release_date"] = (
        pd.to_datetime(out["release_date"], utc=True, errors="coerce").dt.tz_localize(None)
    )
    out["days_since_release"] = (today - out["release_date"]).dt.days
    out["release_year"] = out["release_date"].dt.year.astype("Int64")
    # Bucket song age so the dashboard can compare "new" vs "classic" hits.
    out["age_group"] = pd.cut(
        out["days_since_release"],
        bins=[-1, 90, 365, 365 * 5, float("inf")],
        labels=["< 3 months", "3-12 months", "1-5 years", "5+ years"],
    )
    return out


def build_dataset(charts, lookup_cache, today=None):
    """Full transform: flatten, merge lookup details, clean, label genres."""
    chart_df = charts_to_frame(charts)
    lookup_df = lookup_to_frame(lookup_cache)

    # Left join keeps every chart row even when the lookup missed a track.
    df = chart_df.merge(lookup_df, on="track_id", how="left", validate="many_to_one")

    df = clean(df, today=today)
    # English lookup genre first; the feed genre (often translated) as fallback.
    df["genre_en"] = df["genre_en"].fillna(df["feed_genre"])
    df["genre"] = df["genre_en"].apply(simplify_genre)
    df["duration_min"] = (df["duration_sec"] / 60).round(2)
    df["countries_charting"] = df.groupby("track_id")["country"].transform("nunique")
    return df
