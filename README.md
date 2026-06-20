# 🎬 Movies Data Scraper

> Turn Wikipedia's *List of highest-grossing films* into a clean, structured,
> ready-to-use CSV dataset with a single command.

This is a focused **web scraping** tool. It demonstrates the full journey from a
raw HTML page to clean, typed, analysis-ready data — and finishes with a
lightweight profile of what was collected (record counts, year range, missing
values). No heavy analysis; the job here is *getting good data, cleanly*.

---

## ✨ What it does

1. Fetches the Wikipedia page **[List of highest-grossing films](https://en.wikipedia.org/wiki/List_of_highest-grossing_films)**.
2. Locates the main rankings table and parses it row by row.
3. Cleans every field:
   - Currency text → integer (`"$2,923,706,026"` → `2923706026`)
   - Year text → integer
   - Removes footnote markers (`[1]`, `[# 3]`), citation superscripts and
     legend symbols (`†`, `‡`) from titles
   - Drops citation-only columns
4. Saves the result to **`data/movies.csv`**.
5. Prints a clean **data profile** to the console.

---

## 📚 Source & why it's appropriate to scrape

The data comes from **Wikipedia**, whose text content is published under the
[Creative Commons Attribution-ShareAlike (CC BY-SA)](https://en.wikipedia.org/wiki/Wikipedia:Copyrights)
license — it is explicitly free to reuse with attribution. Wikipedia is a
public, openly-licensed encyclopedia, which makes it an ideal, low-risk target
for a scraping demonstration. This tool reads a single public article, at a
gentle pace, exactly as a respectful client should.

---

## 🤝 Respectful scraping practices

Good scraping is as much about *etiquette* as it is about parsing. This project
deliberately follows the practices a professional would expect:

| Practice | How it's implemented |
| --- | --- |
| **Descriptive User-Agent** | Identifies the tool honestly (no browser spoofing) so the host knows who is calling. |
| **Request delay** | A configurable `time.sleep` around the request keeps load on the server low. |
| **Timeout** | Every request has an explicit timeout so the tool never hangs indefinitely. |
| **Graceful error handling** | Network/parse failures raise a clear `ScraperError` and exit cleanly — no stack-trace spam. |
| **Structure-tolerant parsing** | The table and its columns are detected by content, not by fixed position, so the scraper survives layout changes. |
| **Secure by default** | TLS certificate verification stays **on** at all times (with optional OS-trust-store support for corporate proxies). |

---

## 🚀 Quick start

```bash
# 1. (optional) create a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 2. install dependencies
pip install -r requirements.txt

# 3. run it — one command does everything
python main.py
```

The clean dataset will be written to `data/movies.csv`.

---

## 📊 Example output

### Console summary

```
============================================================
DATA SUMMARY
============================================================
Records scraped : 50
Columns         : 5  ->  rank, peak, title, release_year, worldwide_gross
Release years   : 1997 - 2025
Highest gross   : $2,923,710,708 ("Avatar")
Lowest gross    : $1,045,713,802 ("Pirates of the Caribbean: On Stranger Tides")
Missing values  : none

First 5 rows:
============================================================
 rank  peak                    title  release_year  worldwide_gross
    1     1                   Avatar          2009       2923710708
    2     1        Avengers: Endgame          2019       2797501328
    3     3 Avatar: The Way of Water          2022       2334484620
    4     1                  Titanic          1997       2257906828
    5     5                 Ne Zha 2          2025       2215690000
============================================================
```

### Clean CSV (`data/movies.csv`)

```csv
rank,peak,title,release_year,worldwide_gross
1,1,Avatar,2009,2923710708
2,1,Avengers: Endgame,2019,2797501328
3,3,Avatar: The Way of Water,2022,2334484620
4,1,Titanic,1997,2257906828
5,5,Ne Zha 2,2025,2215690000
```

> Numbers reflect the live Wikipedia page at scrape time and will update as the
> article does.

---

## 🗂️ Project structure

```
movies-data-scraper/
├── src/
│   └── scraper.py      # fetching, parsing & cleaning logic
├── data/
│   └── movies.csv      # output: clean, structured dataset
├── main.py             # runs the scraper + prints the data profile
├── requirements.txt
├── README.md
└── .gitignore
```

---

## 🧰 Tech stack

- **[requests](https://requests.readthedocs.io/)** — HTTP fetching with headers, timeout and error handling
- **[BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/) + [lxml](https://lxml.de/)** — robust HTML parsing
- **[pandas](https://pandas.pydata.org/)** — data structuring, typing and CSV export
- **[truststore](https://truststore.readthedocs.io/)** *(optional)* — OS trust store for TLS-inspecting proxies
- **Python 3.10+**

---

## 🔧 Adaptable by design

The scraping pipeline — *fetch → locate table → parse → clean → type → export* —
is generic. **I can adapt this tool to almost any table-based source** (other
Wikipedia lists, public statistics pages, catalog/listing sites), tailoring the
cleaning rules and output schema to your exact needs. If you have a data source
in mind, this is the foundation it would be built on.

---

## ⚠️ Notes

- Wikipedia's table layout can change over time. The scraper is built to fail
  gracefully and report clearly if the expected structure is no longer present.
- Please scrape responsibly and review a site's `robots.txt` and terms before
  pointing a scraper at it.

---

## 📄 License

Released under the [MIT License](LICENSE).
