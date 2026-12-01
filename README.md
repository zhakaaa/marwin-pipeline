# Marwin.kz products pipeline: website → SQLite

This is the final project for the Data Collection course. It is a mini data pipeline that:

1. **Scrapes** products from the dynamic website [marwin.kz](https://www.marwin.kz) with **Playwright**.
2. **Cleans and preprocesses** the data with **pandas**.
3. **Loads** the result into a **SQLite3** table.
4. **Automates** all three steps with an **Apache Airflow** DAG that runs once a day.

## Website

**MARWIN** (marwin.kz) is a Kazakhstan online store for books, toys, video games, electronics, gifts and stationery. It suits this project because it needs JavaScript to show products:

- The site is a **Next.js single-page app**. The raw HTML from `curl` has no product cards; they are rendered in the browser by JavaScript.
- Category pages use **infinite scroll**. Each scroll triggers an XHR request to `/v1/catalog/products?category_id=…&page=N`, and 12 more products appear.
- The product grid is **virtualized**: rows that scroll out of view are removed from the DOM. So you cannot simply "scroll to the end and read the page".
- On a first visit the site shows a **"confirm your delivery city" popup** that can block scrolling.
- Before the category's own products arrive, the grid briefly shows a **placeholder product list**.

Scraped categories: Books, Toys & games, Video games & consoles, New Year goods, and Headphones & audio. That is up to 150 products per category. Prices are shown for the default delivery city, Almaty.

## Project structure

```
marwin-pipeline/
├── README.md
├── requirements.txt
├── airflow_dag.py            # Airflow DAG: scrape >> clean >> load
├── airflow_env.sh            # environment variables for running Airflow locally
├── .airflowignore            # keeps Airflow from scanning .venv, src, data …
├── sql/
│   └── create_table.sql      # SQLite table schema (table `products`)
├── src/
│   ├── scraper.py            # Playwright scraper  -> data/raw_products.csv
│   ├── cleaner.py            # pandas cleaning     -> data/clean_products.csv
│   └── loader.py             # SQLite upsert       -> data/output.db
├── data/
│   ├── raw_products.csv      # raw scraped data (strings as on the site)
│   ├── clean_products.csv    # cleaned dataset
│   └── output.db             # SQLite database
├── logs_proof/               # task logs of the successful Airflow runs
├── scripts/                  # export_airflow_logs.py, build_report.py
├── report/                   # Final_Project_Report.pdf + Airflow screenshots
└── slides/                   # Marwin_Pipeline_Slides.pdf (8 slides for the defense)
```

## Setup

You need Python **3.12**. Airflow 3.1 does not support newer versions. The easiest way is with [uv](https://docs.astral.sh/uv/), which downloads Python 3.12 if you don't have it:

```bash
uv venv --python 3.12 .venv
```

```bash
uv pip install --python .venv "apache-airflow==3.1.3" --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-3.1.3/constraints-3.12.txt"
```

```bash
uv pip install --python .venv playwright pandas
```

```bash
.venv/bin/python -m playwright install chromium
```

```bash
source .venv/bin/activate
```

Without uv: create the venv with `python3.12 -m venv .venv`, activate it, and run the same installs with `pip install …`. Then run `playwright install chromium`.

## How to run the scraping (without Airflow)

Run each step on its own from the project folder:

```bash
python src/scraper.py
```

```bash
python src/cleaner.py
```

```bash
python src/loader.py
```

- `scraper.py` opens every category in headless Chromium. It waits for the category's products XHR, confirms the city popup, and scrolls step by step. After every step it reads the cards currently in the DOM, keyed by product URL. If loading stalls for 20 s, it reloads the page (up to 3 times). Result: `data/raw_products.csv` (about 750 rows).
- `cleaner.py` normalizes text, converts prices and discounts to numbers, handles missing values, validates, and removes duplicates. Result: `data/clean_products.csv` (about 700 rows).
- `loader.py` creates the table from `sql/create_table.sql` and upserts the rows into `data/output.db`.

## How to run Airflow

```bash
source airflow_env.sh
```

```bash
airflow standalone
```

`airflow_env.sh` makes Airflow use this project: `AIRFLOW_HOME=./airflow_home`, the DAGs folder is the project root, and example DAGs are turned off. `airflow standalone` starts the scheduler, DAG processor and web UI at <http://localhost:8080>. The login and password are printed in the terminal and saved in `airflow_home/simple_auth_manager_passwords.json.generated`.

In a second terminal, unpause the DAG and trigger a run:

```bash
source airflow_env.sh && airflow dags unpause marwin_products_pipeline
```

```bash
source airflow_env.sh && airflow dags trigger marwin_products_pipeline
```

```bash
source airflow_env.sh && airflow dags list-runs marwin_products_pipeline
```

**DAG `marwin_products_pipeline`**

| Setting | Value |
|---|---|
| Tasks | `scrape` → `clean` → `load` (PythonOperator) |
| Schedule | `@daily` (at most once every 24 hours), `catchup=False`, `max_active_runs=1` |
| Retries | 2 per task, `retry_delay` = 5 min, `execution_timeout` = 45 min |
| Logging | every step logs row counts; each task starts with `=== STEP n/3 … ===`, and the last task logs `=== PIPELINE OK … ===` |
| Data passing | through files; XCom carries only row counts |

The DAG runs on its `@daily` schedule. The extra runs on 2026-12-01 in `logs_proof/` (one scheduled run, three manual runs) were manual test triggers with `airflow dags trigger`; they do not change the schedule.

## Presentation

8 slides for the defense: `slides/Marwin_Pipeline_Slides.pdf`. The slides have speaker notes in the online version.

1. Title
2. Why marwin.kz needs a real browser
3. Pipeline overview
4. Scraping problems and solutions
5. Cleaning
6. SQLite storage
7. Airflow DAG
8. Results

## Report

The report is in `report/Final_Project_Report.pdf`. It is built from the real data, logs and screenshots by `scripts/build_report.py`. Before submitting, fill in the title page (university, students, group, instructor, city) in the constants at the top of that script, then rebuild:

```bash
.venv/bin/python scripts/build_report.py
```

Logs of the successful runs are in `logs_proof/` (converted to readable text by `scripts/export_airflow_logs.py`).

## Expected output

- `data/raw_products.csv`: about 750 raw rows with columns `category, title, url, price_text, old_price_text, cashback_text, prime_text, badges_text, image_url, scraped_at`
- `data/clean_products.csv`: about 700 clean rows (the minimum required is 200)
- `data/output.db`: SQLite database with table `products`:

| column | type | meaning |
|---|---|---|
| product_id | INTEGER PK | id from the product URL |
| title | TEXT | product name |
| brand | TEXT | brand or author (text before `:`) |
| category | TEXT | catalog category |
| price_kzt | INTEGER | current price, ₸ |
| old_price_kzt | INTEGER NULL | price before discount |
| discount_pct | INTEGER | discount %, 0 if none |
| cashback_price_kzt | INTEGER NULL | price after bonus cashback |
| cashback_kzt | INTEGER NULL | cashback amount |
| prime_price_kzt | INTEGER NULL | price with a Prime subscription |
| is_hit | INTEGER 0/1 | "Хит" (bestseller) badge |
| url, image_url | TEXT | product page and image |
| scraped_at, loaded_at | TEXT | UTC timestamps |

To check the table:

```bash
sqlite3 data/output.db "SELECT category, COUNT(*), ROUND(AVG(price_kzt)) FROM products GROUP BY category;"
```

The load is an **upsert** on `product_id`. Each daily run updates prices of known products and adds new ones, so the table grows over time without duplicates.

Sample of the Airflow log of a successful run:

```
marwin_pipeline: === STEP 1/3 SCRAPE finished: 750 raw rows -> data/raw_products.csv ===
src.cleaner: [5] removed 48 duplicate products (same item in several categories) -> 702 rows
marwin_pipeline: === STEP 2/3 CLEAN finished: 702 clean rows -> data/clean_products.csv ===
src.loader: Upserted 702 rows: table had 0 rows, now 702 (702 new)
src.loader: LOAD DONE: SELECT COUNT(*) FROM products = 702
marwin_pipeline: === PIPELINE OK: scrape -> clean -> load completed ===
```
