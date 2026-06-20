"""
Entry point for the movies data scraper.

Run it with::

    python main.py

It scrapes Wikipedia's "List of highest-grossing films", writes the clean
result to ``data/movies.csv``, and prints a lightweight profile of the data
(record/column counts, year range, gross extremes, missing values, a preview).

This is a *scraping* tool: the summary is a quick data profile, not analysis.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import pandas as pd

from src.scraper import ScraperError, scrape_highest_grossing_films

# Where the clean CSV is written.
OUTPUT_PATH = Path(__file__).parent / "data" / "movies.csv"

logger = logging.getLogger("movies_data_scraper")


def configure_logging() -> None:
    """Set up clean, timestamped console logging for each pipeline step."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )


def save_dataframe(df: pd.DataFrame, output_path: Path = OUTPUT_PATH) -> None:
    """Write the clean DataFrame to CSV, creating the folder if needed."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False, encoding="utf-8")
    logger.info("Saved %d rows to %s", len(df), output_path)


def print_summary(df: pd.DataFrame) -> None:
    """Print a lightweight, human-readable profile of the scraped data.

    Intentionally descriptive (a data profile), not analytical: counts,
    ranges, extremes, and missing-value coverage.
    """
    line = "=" * 60
    print(f"\n{line}\nDATA SUMMARY\n{line}")

    # Shape.
    rows, cols = df.shape
    print(f"Records scraped : {rows}")
    print(f"Columns         : {cols}  ->  {', '.join(df.columns)}")

    # Year range.
    if "release_year" in df.columns and df["release_year"].notna().any():
        year_min = int(df["release_year"].min())
        year_max = int(df["release_year"].max())
        print(f"Release years   : {year_min} - {year_max}")

    # Gross extremes (formatted for readability).
    if "worldwide_gross" in df.columns and df["worldwide_gross"].notna().any():
        top = df.loc[df["worldwide_gross"].idxmax()]
        bottom = df.loc[df["worldwide_gross"].idxmin()]
        title_col = "title" if "title" in df.columns else None
        top_label = f' ("{top[title_col]}")' if title_col else ""
        bottom_label = f' ("{bottom[title_col]}")' if title_col else ""
        print(f"Highest gross   : ${int(top['worldwide_gross']):,}{top_label}")
        print(f"Lowest gross    : ${int(bottom['worldwide_gross']):,}{bottom_label}")

    # Missing values.
    missing = df.isna().sum()
    missing = missing[missing > 0]
    if missing.empty:
        print("Missing values  : none")
    else:
        print("Missing values  :")
        for col, count in missing.items():
            pct = count / rows * 100
            print(f"    - {col}: {count} ({pct:.1f}%)")

    # Preview.
    print(f"\nFirst 5 rows:\n{line}")
    with pd.option_context("display.max_columns", None, "display.width", 120):
        print(df.head().to_string(index=False))
    print(line)


def main() -> int:
    """Run the full scrape -> save -> summarise pipeline.

    Returns a process exit code (0 = success, 1 = handled failure).
    """
    configure_logging()
    logger.info("Starting movies data scraper")

    try:
        logger.info("Step 1/3: Scraping highest-grossing films from Wikipedia")
        df = scrape_highest_grossing_films()

        logger.info("Step 2/3: Saving clean data to CSV")
        save_dataframe(df)

        logger.info("Step 3/3: Building data summary")
        print_summary(df)
    except ScraperError as exc:
        # Expected failure mode (network/parse): fail clearly, not with a stack trace.
        logger.error("Scraping failed: %s", exc)
        return 1
    except Exception as exc:  # noqa: BLE001 - last-resort guard for a CLI tool
        logger.exception("Unexpected error: %s", exc)
        return 1

    logger.info("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
