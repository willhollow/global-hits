"""Tests for the transform step. No network needed: they use small fake entries.

Run:  python -m pytest
"""
import pandas as pd
import pytest

from pipeline import transform


def make_entry(track_id="1", title="Song", artist="Artist", genre="Pop",
               release="2026-11-01T00:00:00-07:00"):
    """Build a fake chart-feed entry shaped like the real iTunes JSON."""
    entry = {
        "id": {"attributes": {"im:id": track_id}},
        "im:name": {"label": title},
        "im:artist": {"label": artist},
        "im:collection": {"im:name": {"label": "Album"}},
        "category": {"attributes": {"label": genre}},
    }
    if release is not None:
        entry["im:releaseDate"] = {"label": release}
    return entry


# --- dig -----------------------------------------------------------------------
def test_dig_returns_nested_value():
    assert transform.dig({"a": {"b": {"c": 5}}}, "a", "b", "c") == 5


def test_dig_returns_none_for_missing_key():
    assert transform.dig({"a": {}}, "a", "b", "c") is None


def test_dig_returns_none_when_path_hits_a_non_dict():
    assert transform.dig({"a": "text"}, "a", "b") is None


# --- flatten_entry -------------------------------------------------------------
def test_flatten_entry_pulls_out_fields():
    row = transform.flatten_entry(make_entry(track_id="42", title="Hit"))
    assert row["track_id"] == "42"
    assert row["title"] == "Hit"
    assert row["feed_genre"] == "Pop"


def test_flatten_entry_handles_missing_release_date():
    # The real AU chart had songs like this and crashed the first version.
    row = transform.flatten_entry(make_entry(release=None))
    assert row["release_date"] is None


# --- simplify_genre ------------------------------------------------------------
@pytest.mark.parametrize("raw, expected", [
    ("Christmas: Pop", "Holiday"),
    ("Holiday", "Holiday"),
    ("christmas", "Holiday"),
    ("Pop", "Pop"),
    ("  J-Pop ", "J-Pop"),
    (None, "Unknown"),
    ("", "Unknown"),
])
def test_simplify_genre(raw, expected):
    assert transform.simplify_genre(raw) == expected


# --- charts_to_frame / build_dataset ---------------------------------------------
def test_charts_to_frame_adds_country_and_rank():
    charts = {"us": [make_entry("1"), make_entry("2")], "gb": [make_entry("2")]}
    df = transform.charts_to_frame(charts)
    assert len(df) == 3
    assert df.loc[df["country"] == "US", "rank"].tolist() == [1, 2]


def test_charts_to_frame_with_no_data_raises():
    with pytest.raises(ValueError):
        transform.charts_to_frame({})


def test_build_dataset_merges_and_keeps_unmatched_rows():
    charts = {"us": [make_entry("1", genre="Pop"), make_entry("2", genre="Fêtes")],
              "de": [make_entry("1")]}
    lookup = {
        "1": {"trackId": 1, "primaryGenreName": "Pop", "trackTimeMillis": 180000},
        "2": None,  # lookup didn't find this track
    }
    df = transform.build_dataset(charts, lookup, today="2026-12-14")

    assert len(df) == 3                                   # left join keeps all rows
    song1 = df[df["track_id"] == "1"].iloc[0]
    assert song1["duration_min"] == 3.0
    assert song1["countries_charting"] == 2
    song2 = df[df["track_id"] == "2"].iloc[0]
    assert pd.isna(song2["duration_min"])
    assert song2["genre"] == "Fêtes"                      # fell back to feed genre


def test_clean_age_groups():
    df = pd.DataFrame({
        "title": ["new", "old"], "artist": ["a", "b"],
        "release_date": ["2026-12-01T00:00:00-07:00", "1994-10-28T00:00:00-07:00"],
    })
    out = transform.clean(df, today="2026-12-14")
    assert out["age_group"].astype(str).tolist() == ["< 3 months", "5+ years"]
    assert out["release_year"].tolist() == [2026, 1994]
