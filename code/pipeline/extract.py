"""EXTRACT: get raw data from the two iTunes endpoints.

* fetch_chart()      - one country's Top Songs feed (source 1)
* lookup_tracks()    - track details from the Lookup API (source 2),
                       batched and cached on disk
"""
import json
import logging
import time

import requests

from pipeline import config

log = logging.getLogger(__name__)


def get_json(url, params=None):
    """GET a URL and return parsed JSON, retrying on network/server errors.

    Apple's newer chart feed returned 504s while I was building this, so
    every request goes through here: timeouts and 5xx errors are retried
    with a growing wait (1s, 2s, 4s); 4xx errors are not retried because
    asking again won't help.
    """
    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            response = requests.get(url, params=params, timeout=config.REQUEST_TIMEOUT)
            if response.status_code >= 500:
                raise requests.HTTPError(f"server error {response.status_code}", response=response)
            response.raise_for_status()
            return response.json()
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as err:
            status = getattr(err.response, "status_code", None)
            if status is not None and status < 500:
                raise  # client error: give up right away
            if attempt == config.MAX_RETRIES:
                raise
            wait = 2 ** (attempt - 1)
            log.warning("Request failed (%s). Retry %d/%d in %ds",
                        err, attempt, config.MAX_RETRIES - 1, wait)
            time.sleep(wait)


def fetch_chart(country, limit=config.CHART_LIMIT):
    """Return the list of raw entries in one country's Top Songs chart."""
    url = config.CHART_URL.format(country=country, limit=limit)
    data = get_json(url)
    return data.get("feed", {}).get("entry", [])


def fetch_all_charts(countries=config.COUNTRIES, limit=config.CHART_LIMIT):
    """Fetch every country's chart. A failing country is logged and skipped.

    Returns {country_code: [entries]}.
    """
    charts = {}
    for country in countries:
        try:
            charts[country] = fetch_chart(country, limit)
            log.info("Chart %s: %d songs", country.upper(), len(charts[country]))
        except requests.RequestException as err:
            log.error("Skipping %s chart: %s", country.upper(), err)
        time.sleep(config.PAUSE_SECONDS)
    return charts


# --- Lookup API with an on-disk cache -------------------------------------------
def load_cache(path=config.CACHE_FILE):
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_cache(cache, path=config.CACHE_FILE):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cache, f)


def chunks(items, size):
    """Yield successive slices of `items` of length `size`."""
    for i in range(0, len(items), size):
        yield items[i:i + size]


def lookup_tracks(ids_by_country, cache_path=config.CACHE_FILE):
    """Return {track_id: lookup_result_or_None} for every id given.

    ids_by_country: {country_code: [track_id, ...]}. Ids are looked up in the
    store they charted in, since a store-exclusive track may not exist
    elsewhere. lang=en_us makes genre names English in every store.
    Only ids missing from the cache hit the API.
    """
    cache = load_cache(cache_path)
    calls = 0
    for country, ids in ids_by_country.items():
        todo = [tid for tid in ids if tid not in cache]
        for batch in chunks(todo, config.LOOKUP_BATCH_SIZE):
            params = {"id": ",".join(batch), "country": country,
                      "entity": "song", "lang": "en_us"}
            try:
                results = get_json(config.LOOKUP_URL, params).get("results", [])
            except requests.RequestException as err:
                log.error("Lookup failed for %s batch: %s", country.upper(), err)
                continue
            calls += 1
            found = {str(r["trackId"]): r for r in results if r.get("wrapperType") == "track"}
            for tid in batch:
                cache[tid] = found.get(tid)   # None = not found, don't ask again
            time.sleep(config.PAUSE_SECONDS)
    save_cache(cache, cache_path)
    log.info("Lookup: %d API calls, %d ids cached", calls, len(cache))
    return cache
