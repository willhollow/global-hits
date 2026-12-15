"""Run the whole pipeline (extract -> transform -> load).

    python code/project.py  [--countries us gb jp] [--limit 50]

The pipeline code lives in the code/pipeline/ package; this file just runs it.
"""
import argparse
import json
import logging
import sys
from datetime import date

from pipeline import config, extract, load, transform


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Build the Global Hits dataset.")
    parser.add_argument("--countries", nargs="+", default=config.COUNTRIES,
                        help="iTunes store codes, e.g. us gb jp")
    parser.add_argument("--limit", type=int, default=config.CHART_LIMIT,
                        help="songs per country chart (max 100)")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s",
                        datefmt="%H:%M:%S")
    log = logging.getLogger("pipeline")
    today = date.today()

    # 1. EXTRACT ---------------------------------------------------------------
    log.info("Extract: %d country charts", len(args.countries))
    countries = [c.lower() for c in args.countries]
    charts = extract.fetch_all_charts(countries, limit=args.limit)
    if not charts:
        log.error("No charts downloaded - check the country codes and your internet connection.")
        return 1

    # Keep the raw feed for this day, so a run can be re-checked later.
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    with open(config.RAW_DIR / f"charts_{today}.json", "w", encoding="utf-8") as f:
        json.dump(charts, f)

    ids_by_country = {}
    for country, entries in charts.items():
        ids = {transform.dig(e, "id", "attributes", "im:id") for e in entries}
        ids_by_country[country] = sorted(i for i in ids if i)
    lookup_cache = extract.lookup_tracks(ids_by_country)

    # 2. TRANSFORM -------------------------------------------------------------
    df = transform.build_dataset(charts, lookup_cache, today=today)
    matched = df["duration_sec"].notna().mean()
    log.info("Transform: %d rows, %.0f%% matched in lookup", len(df), matched * 100)

    # 3. LOAD ------------------------------------------------------------------
    load.save_latest(df)
    load.append_history(df, today)
    log.info("Done. Start the dashboard with:  streamlit run code/dashboard.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
