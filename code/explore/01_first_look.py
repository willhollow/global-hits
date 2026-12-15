"""
Stage 1 - first look at the data.

Goal: figure out what the iTunes "Top Songs" feed actually gives back
before writing any real pipeline code. This is scratch work and is kept
on purpose so the development history shows where the project started.

Run:  python code/explore/01_first_look.py
"""
import json
import os

import requests

COUNTRY = "us"
URL = f"https://itunes.apple.com/{COUNTRY}/rss/topsongs/limit=10/json"

response = requests.get(URL, timeout=10)
print("Status code:", response.status_code)

data = response.json()

# Save the raw response so I can open it and read the structure.
os.makedirs("cache/raw", exist_ok=True)
with open("cache/raw/first_look_us.json", "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2)

# The songs live under feed -> entry (a list of dicts).
entries = data["feed"]["entry"]
print("Number of songs:", len(entries))
print("Keys in one entry:", list(entries[0].keys()))

# Every value is wrapped like {"label": "..."} - annoying, needs cleaning later.
for rank, song in enumerate(entries, start=1):
    title = song["im:name"]["label"]
    artist = song["im:artist"]["label"]
    genre = song["category"]["attributes"]["label"]
    print(f"{rank:>2}. {title} - {artist} ({genre})")
