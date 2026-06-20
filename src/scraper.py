"""
Scraper for Wikipedia's "List of highest-grossing films".

This module turns a raw Wikipedia page into a clean, structured pandas
DataFrame. It is deliberately defensive: Wikipedia tables change over time,
so the column detection and value parsing are tolerant of layout shifts and
fail gracefully with clear error messages.

Respectful scraping practices used here:
    * A descriptive, honest User-Agent header (no browser spoofing).
    * A configurable delay between/around requests (``REQUEST_DELAY``).
    * An explicit request timeout so the tool never hangs forever.
    * Narrow, explicit error handling that surfaces actionable messages.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass

import pandas as pd
import requests
from bs4 import BeautifulSoup
from bs4.element import Tag

logger = logging.getLogger(__name__)

# Optional robustness: in environments that sit behind a TLS-inspecting proxy
# (common on corporate networks), the bundled certifi roots won't validate the
# proxy's re-signed certificate. `truststore` makes Python verify against the
# operating system's trust store instead, which *does* contain that proxy root.
# It is entirely optional -- when it isn't installed we simply fall back to the
# default certifi verification, which is correct on a normal connection.
# Either way, certificate verification stays ON; we never disable it.
try:  # pragma: no cover - environment dependent
    import truststore

    truststore.inject_into_ssl()
    logger.debug("truststore enabled: verifying TLS against the OS trust store.")
except ImportError:  # pragma: no cover - environment dependent
    logger.debug("truststore not installed; using default certifi verification.")

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #

SOURCE_URL = "https://en.wikipedia.org/wiki/List_of_highest-grossing_films"

# A descriptive User-Agent is good scraping etiquette: it tells the server who
# is making the request and how to get in touch, instead of pretending to be a
# regular browser.
HEADERS = {
    "User-Agent": (
        "movies-data-scraper/1.0 (educational portfolio project; "
        "contact: example@example.com)"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

# Seconds to wait around the network request. Keeps load on Wikipedia low and
# makes the tool a well-behaved client even though it only hits one page.
REQUEST_DELAY = 1.0

# Seconds before a stalled request is aborted.
REQUEST_TIMEOUT = 30

# Canonical output schema. The scraper maps whatever the page exposes onto
# these names so downstream code (and the CSV) stays stable.
COLUMN_ALIASES = {
    "rank": "rank",
    "peak": "peak",
    "title": "title",
    "film": "title",
    "worldwide gross": "worldwide_gross",
    "worldwidegross": "worldwide_gross",
    "gross": "worldwide_gross",
    "year": "release_year",
    "release year": "release_year",
    "directors": "directors",
    "director": "directors",
    "director(s)": "directors",
}


class ScraperError(RuntimeError):
    """Raised when the page cannot be fetched or parsed into usable data."""


@dataclass
class ScrapeResult:
    """Container for the scraped data plus a little provenance metadata."""

    data: pd.DataFrame
    source_url: str
    columns_found: list[str]


# --------------------------------------------------------------------------- #
# Networking
# --------------------------------------------------------------------------- #

def fetch_page(url: str = SOURCE_URL, *, delay: float = REQUEST_DELAY) -> str:
    """Download the raw HTML for ``url``.

    Args:
        url: The page to fetch.
        delay: Seconds to sleep before returning, to stay gentle on the host.

    Returns:
        The page HTML as text.

    Raises:
        ScraperError: If the request fails for any network/HTTP reason.
    """
    logger.info("Fetching page: %s", url)
    try:
        response = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
    except requests.exceptions.RequestException as exc:
        raise ScraperError(f"Failed to fetch {url}: {exc}") from exc

    # Be polite: pause around the request even though we only make one.
    time.sleep(delay)

    logger.info("Fetched %d characters of HTML", len(response.text))
    return response.text


# --------------------------------------------------------------------------- #
# Cleaning helpers
# --------------------------------------------------------------------------- #

# Matches Wikipedia footnote markers such as [1], [12], [a], [# 1], [note 2].
_REFERENCE_RE = re.compile(r"\[[^\]]*\]")
# Keeps only digits (used when parsing integers / years).
_NON_DIGIT_RE = re.compile(r"[^\d]")
# Finds the first 4-digit year (1900-2099) inside a string.
_YEAR_RE = re.compile(r"(19|20)\d{2}")
# Captures the dollar amount in a gross cell, ignoring any prefix/suffix noise.
_CURRENCY_RE = re.compile(r"\$\s*([\d,]+)(?:\.\d+)?")
# Column names (normalised) that hold nothing but citation markers.
_REFERENCE_COLUMNS = {"ref", "refs", "reference", "references", "ref_s", "notes"}


# Legend symbols Wikipedia appends to titles (e.g. "†" = still in release).
_LEGEND_MARKERS_RE = re.compile(r"[†‡§♦*]")


def clean_text(value: str) -> str:
    """Strip footnote markers and collapse whitespace in a cell's text."""
    if value is None:
        return ""
    text = _REFERENCE_RE.sub("", str(value))
    return re.sub(r"\s+", " ", text).strip()


def clean_title(value: str) -> str:
    """Clean a film title: drop footnotes and trailing legend markers (†, ‡, …)."""
    text = _LEGEND_MARKERS_RE.sub("", clean_text(value))
    return re.sub(r"\s+", " ", text).strip()


def parse_int(value: str) -> "int | None":
    """Extract a plain integer (e.g. a rank) from a cell. ``None`` if absent."""
    digits = _NON_DIGIT_RE.sub("", clean_text(value))
    return int(digits) if digits else None


def parse_gross(value: str) -> "int | None":
    """Convert a gross string like ``"$2,923,706,026"`` into ``2923706026``.

    The amount is anchored on the ``$`` sign so that stray citation markers
    (Wikipedia sometimes prefixes the figure with a footnote letter or digit)
    cannot corrupt the number. Returns ``None`` when no amount is present, so
    missing/garbled values are represented honestly rather than as a 0.
    """
    cleaned = clean_text(value)
    match = _CURRENCY_RE.search(cleaned)
    if match:
        digits = _NON_DIGIT_RE.sub("", match.group(1))
        return int(digits) if digits else None
    # No '$' found: fall back to the first contiguous run of digits.
    return parse_int(cleaned)


def parse_year(value: str) -> "int | None":
    """Extract a 4-digit release year from a cell. Returns ``None`` if absent."""
    cleaned = clean_text(value)
    match = _YEAR_RE.search(cleaned)
    return int(match.group(0)) if match else None


# --------------------------------------------------------------------------- #
# Table parsing
# --------------------------------------------------------------------------- #

def _cell_text(cell: Tag) -> str:
    """Return a cell's visible text with Wikipedia clutter removed.

    Two kinds of clutter are stripped before reading the text:
        * ``<sup>`` superscripts -- footnote/citation markers that otherwise
          leak stray letters or digits into the values (e.g. a ``T`` before a
          gross figure, or a digit that would corrupt the number).
        * Hidden ``display:none`` spans -- sort-key helpers used by sortable
          tables, never meant to be read as data.
    """
    for junk in cell.select("sup, span[style*='display:none'], style"):
        junk.decompose()
    return cell.get_text(" ", strip=True)


def _normalise_header(text: str) -> str:
    """Map a raw header label onto a canonical column name (or a slug)."""
    cleaned = clean_text(text).lower()
    if cleaned in COLUMN_ALIASES:
        return COLUMN_ALIASES[cleaned]
    # Fall back to a safe snake_case slug for unrecognised columns.
    return re.sub(r"[^a-z0-9]+", "_", cleaned).strip("_") or "column"


def _find_main_table(soup: BeautifulSoup) -> Tag:
    """Return the first ``wikitable`` that looks like the rankings table.

    We identify it by a header containing the word "gross" rather than by
    position, so the scraper survives the page gaining intro tables.
    """
    tables = soup.find_all("table", class_="wikitable")
    if not tables:
        raise ScraperError("No 'wikitable' elements found on the page.")

    for table in tables:
        headers = " ".join(th.get_text(" ", strip=True).lower() for th in table.find_all("th"))
        if "gross" in headers:
            return table

    # Nothing matched our heuristic; fall back to the first table but warn.
    logger.warning("No table with a 'gross' header found; using the first wikitable.")
    return tables[0]


def _extract_headers(table: Tag) -> list[str]:
    """Read the column headers from the first row that contains ``<th>`` cells."""
    for row in table.find_all("tr"):
        header_cells = row.find_all("th")
        if header_cells:
            return [_normalise_header(th.get_text(" ", strip=True)) for th in header_cells]
    raise ScraperError("Could not locate a header row in the main table.")


def _is_header_row(cells: list[Tag]) -> bool:
    """A row is a header when every cell is a ``<th>``."""
    return all(cell.name == "th" for cell in cells)


def _extract_rows(table: Tag, headers: list[str]) -> list[dict]:
    """Turn the table body into a list of ``{column: raw_text}`` dicts."""
    records: list[dict] = []
    for row in table.find_all("tr"):
        # A data row mixes a leading <th scope="row"> (the rank) with <td>s.
        cells = row.find_all(["th", "td"], recursive=False)
        if not cells:
            continue
        # Skip the header row(s): they are entirely <th>.
        if _is_header_row(cells):
            continue

        values = [_cell_text(cell) for cell in cells]
        # Guard against ragged rows (e.g. spanning cells) by zipping safely.
        record = dict(zip(headers, values))
        if record:
            records.append(record)
    return records


def parse_table(html: str) -> ScrapeResult:
    """Parse the page HTML into a raw (uncleaned) DataFrame.

    Args:
        html: The full page HTML.

    Returns:
        A :class:`ScrapeResult` wrapping the raw DataFrame.

    Raises:
        ScraperError: If the expected table/columns cannot be found.
    """
    soup = BeautifulSoup(html, "lxml")
    table = _find_main_table(soup)
    headers = _extract_headers(table)
    logger.info("Detected columns: %s", headers)

    records = _extract_rows(table, headers)
    if not records:
        raise ScraperError("The main table was found but contained no data rows.")

    raw_df = pd.DataFrame(records)
    return ScrapeResult(data=raw_df, source_url=SOURCE_URL, columns_found=headers)


# --------------------------------------------------------------------------- #
# Cleaning pipeline
# --------------------------------------------------------------------------- #

def clean_dataframe(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Apply type conversions and text cleaning to the raw scraped frame.

    The function only touches columns that are actually present, so it adapts
    to whatever the page exposed.
    """
    df = raw_df.copy()

    # Drop citation-only columns (e.g. "Ref(s).") -- they carry no data.
    ref_cols = [c for c in df.columns if c in _REFERENCE_COLUMNS]
    if ref_cols:
        df = df.drop(columns=ref_cols)
        logger.info("Dropped reference column(s): %s", ", ".join(ref_cols))

    # Numeric rank / peak, if present.
    for int_col in ("rank", "peak"):
        if int_col in df.columns:
            df[int_col] = df[int_col].map(parse_int)

    # Title: strip footnotes, legend markers (†, ‡, …) and tidy whitespace.
    if "title" in df.columns:
        df["title"] = df["title"].map(clean_title)

    # Other free-text columns: strip footnotes and tidy whitespace.
    if "directors" in df.columns:
        df["directors"] = df["directors"].map(clean_text)

    # Currency -> integer USD.
    if "worldwide_gross" in df.columns:
        df["worldwide_gross"] = df["worldwide_gross"].map(parse_gross).astype("Int64")

    # Release year -> integer.
    if "release_year" in df.columns:
        df["release_year"] = df["release_year"].map(parse_year).astype("Int64")

    # Keep nullable-int dtype for rank/peak too, for a tidy CSV.
    for int_col in ("rank", "peak"):
        if int_col in df.columns:
            df[int_col] = df[int_col].astype("Int64")

    # Drop any column that ended up entirely empty (all NaN or blank strings).
    blank = df.replace(r"^\s*$", pd.NA, regex=True)
    empty_cols = [c for c in df.columns if blank[c].isna().all()]
    if empty_cols:
        df = df.drop(columns=empty_cols)
        logger.info("Dropped empty column(s): %s", ", ".join(empty_cols))

    # Prefer a sensible column order when the canonical columns exist.
    preferred = ["rank", "peak", "title", "release_year", "worldwide_gross", "directors"]
    ordered = [c for c in preferred if c in df.columns]
    remaining = [c for c in df.columns if c not in ordered]
    df = df[ordered + remaining]

    return df.reset_index(drop=True)


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #

def scrape_highest_grossing_films(url: str = SOURCE_URL) -> pd.DataFrame:
    """Fetch, parse and clean the highest-grossing films table.

    This is the one function callers normally need.

    Returns:
        A clean pandas DataFrame ready to be saved or summarised.

    Raises:
        ScraperError: On any unrecoverable fetch/parse failure.
    """
    html = fetch_page(url)
    result = parse_table(html)
    logger.info("Parsed %d raw rows", len(result.data))

    clean_df = clean_dataframe(result.data)
    logger.info("Cleaned data: %d rows x %d columns", *clean_df.shape)
    return clean_df


if __name__ == "__main__":
    # Allow quick manual testing: `python -m src.scraper`
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    frame = scrape_highest_grossing_films()
    print(frame.head(10).to_string(index=False))
