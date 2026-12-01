"""Build report/Final_Project_Report.pdf from the real project data (HTML -> PDF via Playwright)."""
import base64
import html
import os
import sqlite3

import pandas as pd

# ---- Fill in before submitting, then run: .venv/bin/python scripts/build_report.py ----
UNIVERSITY = "[University name]"
FACULTY = "[Faculty / Department]"
STUDENTS = "[Student 1 full name], [Student 2 full name]"
GROUP = "[group]"
INSTRUCTOR = "[instructor name]"
CITY = "[City]"
# -----------------------------------------------------------------------------------------

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORT_DIR = os.path.join(ROOT, "report")
DB = os.path.join(ROOT, "data", "output.db")


def img(name):
    with open(os.path.join(REPORT_DIR, "img", name), "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode()


def fmt(v):
    """Cell text: NULL -> empty, 799.0 -> 799, long values shortened."""
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v)
    if len(s) > 70:
        s = s[:67] + "…"
    return html.escape(s)


def table(df, cls=""):
    head = "".join(f"<th>{html.escape(str(c))}</th>" for c in df.columns)
    body = "".join(
        "<tr>" + "".join(f"<td>{fmt(v)}</td>" for v in row) + "</tr>"
        for row in df.itertuples(index=False))
    return f"<table class='{cls}'><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def code(path, start=None, end=None):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        lines = f.read().splitlines()
    snippet = "\n".join(lines[start:end])
    return f"<pre>{html.escape(snippet)}</pre>"


raw = pd.read_csv(os.path.join(ROOT, "data", "raw_products.csv"), dtype=str)
clean = pd.read_csv(os.path.join(ROOT, "data", "clean_products.csv"))
con = sqlite3.connect(DB)
total = con.execute("SELECT COUNT(*) FROM products").fetchone()[0]
by_cat = pd.read_sql(
    "SELECT category AS Category, COUNT(*) AS Products, CAST(ROUND(AVG(price_kzt)) AS INT) AS 'Avg price, ₸', "
    "MIN(price_kzt) AS 'Min, ₸', MAX(price_kzt) AS 'Max, ₸', SUM(discount_pct > 0) AS Discounted, "
    "CAST(ROUND(AVG(CASE WHEN discount_pct > 0 THEN discount_pct END)) AS INT) AS 'Avg discount, %' "
    "FROM products GROUP BY category ORDER BY Products DESC", con)
brands = pd.read_sql("SELECT brand AS 'Brand / author', COUNT(*) AS Products FROM products "
                     "WHERE brand IS NOT NULL GROUP BY brand ORDER BY 2 DESC LIMIT 8", con)
sample = pd.read_sql("SELECT product_id, substr(title,1,45) AS title, category, price_kzt, old_price_kzt, "
                     "discount_pct, cashback_kzt, prime_price_kzt, is_hit FROM products "
                     "WHERE old_price_kzt IS NOT NULL ORDER BY discount_pct DESC LIMIT 6", con)
sample2 = pd.read_sql("SELECT product_id, substr(title,1,45) AS title, category, price_kzt, old_price_kzt, "
                      "discount_pct, cashback_kzt, prime_price_kzt, is_hit FROM products "
                      "WHERE old_price_kzt IS NULL ORDER BY RANDOM() LIMIT 4", con)
sample = pd.concat([sample, sample2])
con.close()

ex_raw = raw[raw.old_price_text.notna()].head(1).T.reset_index()
ex_raw.columns = ["raw field", "value (as scraped)"]
ex_raw["value (as scraped)"] = ex_raw["value (as scraped)"].map(lambda v: repr(v)[1:-1] if isinstance(v, str) else v)
pid = clean.product_id[clean.url == "https://www.marwin.kz" + raw[raw.old_price_text.notna()].url.iloc[0]]
ex_clean = clean[clean.product_id.isin(pid)].T.reset_index()
ex_clean.columns = ["clean field", "value"]

bars = ""
mx = by_cat.Products.max()
for _, r in by_cat.iterrows():
    bars += (f"<div class='bar-row'><span class='bar-label'>{html.escape(r.Category)}</span>"
             f"<span class='bar' style='width:{r.Products / mx * 60:.1f}%'></span>"
             f"<span class='bar-val'>{r.Products}</span></div>")

missing_raw = raw.isna().sum()
missing_tbl = pd.DataFrame({"raw column": missing_raw.index, "missing values": missing_raw.values})
missing_tbl = missing_tbl[missing_tbl["missing values"] > 0]

with open(os.path.join(ROOT, "logs_proof", "dag_runs.txt"), encoding="utf-8") as f:
    runs_txt = f.read().strip()
n_sched = runs_txt.count("scheduled__")
n_manual = runs_txt.count("manual__")
log_name = sorted(n for n in os.listdir(os.path.join(ROOT, "logs_proof")) if n.startswith("manual__"))[-1]
with open(os.path.join(ROOT, "logs_proof", log_name), encoding="utf-8") as f:
    key = [l for l in f.read().splitlines()
           if any(k in l for k in ("=== STEP", "SCRAPE DONE", "] ", "CLEAN DONE", "Upserted", "LOAD DONE",
                                   "PIPELINE OK", "done:", "reload"))
           and "unusual_prefix" not in l and "products collected" not in l]
key = [l.replace(ROOT + "/", "").replace("<project>/", "") for l in key]
key_log = "\n".join(l[:20] + l[28:] for l in key)

CSS = """
@page { size: A4; margin: 20mm 18mm; }
body { font-family: 'Times New Roman', Times, serif; font-size: 12pt; line-height: 1.45; color: #111; }
h1 { font-size: 18pt; margin: 0 0 10pt; } h2 { font-size: 15pt; margin: 18pt 0 6pt; border-bottom: 1px solid #999; padding-bottom: 2pt; }
h3 { font-size: 12.5pt; margin: 12pt 0 4pt; }
p { margin: 4pt 0 6pt; text-align: justify; }
table { border-collapse: collapse; width: 100%; font-size: 9pt; margin: 6pt 0 10pt; font-family: Arial, sans-serif; }
th, td { border: 1px solid #aaa; padding: 3pt 5pt; text-align: left; vertical-align: top; }
th { background: #eee; }
table.kv td:last-child { word-break: break-all; }
table.kv td:first-child { width: 28%; }
tr, img, pre { page-break-inside: avoid; }
pre { font-family: Menlo, Consolas, monospace; font-size: 7.6pt; background: #f5f5f5; border: 1px solid #ddd;
      padding: 6pt; white-space: pre-wrap; word-break: break-all; line-height: 1.3; }
code { font-family: Menlo, Consolas, monospace; font-size: 9.5pt; }
img { max-width: 100%; border: 1px solid #ccc; margin: 4pt 0; }
.caption { font-size: 10pt; text-align: center; color: #444; margin-bottom: 10pt; }
.title-page { height: 250mm; display: flex; flex-direction: column; text-align: center; page-break-after: always; }
.title-page .top { font-size: 13pt; line-height: 1.6; }
.title-page .mid { margin-top: 70mm; } .title-page .mid h1 { font-size: 22pt; } .title-page .mid .sub { font-size: 15pt; }
.title-page .who { margin-top: auto; text-align: right; font-size: 13pt; line-height: 1.8; }
.title-page .city { text-align: center; margin-top: 20mm; font-size: 12pt; }
.bar-row { display: flex; align-items: center; font-family: Arial, sans-serif; font-size: 10pt; margin: 3pt 0; }
.bar-label { width: 38%; } .bar { height: 12pt; background: #2f6db5; display: inline-block; margin-right: 6pt; }
.page-break { page-break-before: always; }
ul, ol { margin: 4pt 0 6pt 18pt; padding: 0; } li { margin: 2pt 0; }
"""

HTML = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Final Project Report</title><style>{CSS}</style></head><body>

<div class="title-page">
  <div class="top">{UNIVERSITY}<br>{FACULTY}<br>Course: Data Collection</div>
  <div class="mid">
    <div class="sub">Final Project Report</div>
    <h1>Marwin.kz Products Pipeline:<br>from Website to Database</h1>
    <div class="sub">Playwright · pandas · SQLite3 · Apache Airflow</div>
  </div>
  <div class="who">
    Prepared by: {STUDENTS}<br>
    Group: {GROUP}<br>
    Checked by: {INSTRUCTOR}
  </div>
  <div class="city">{CITY}, 2026</div>
</div>

<h2>1. Objectives</h2>
<p>The goal of the project is to build a complete mini data pipeline that collects data from a dynamic,
JavaScript-rendered website and stores it in a database automatically. The pipeline has to:</p>
<ol>
<li>scrape structured product data from a dynamic website using <b>Playwright</b>;</li>
<li>clean and preprocess the collected data (duplicates, missing values, text normalization, type conversions);</li>
<li>save the processed dataset into a <b>SQLite3</b> table with a clear schema;</li>
<li>automate the whole workflow <i>scraping → cleaning → loading</i> with an <b>Apache Airflow</b> DAG that runs
at most once per day, with logging and retries, and has at least one successful run.</li>
</ol>
<p>The minimum size of the cleaned dataset is 200 records. Our pipeline produces about {len(clean)} clean records per run.</p>

<h2>2. Selected website</h2>
<p><b>MARWIN</b> (<code>https://www.marwin.kz</code>) is a large Kazakhstan online store for books, toys, video games,
electronics, gifts and stationery. We chose it because it is a real, fully dynamic web application:</p>
<ul>
<li><b>JavaScript rendering.</b> The site is a Next.js single-page application. The HTML returned by a plain HTTP request
contains no product cards: they are created by JavaScript in the browser. Libraries like <code>requests</code> +
BeautifulSoup cannot see the data, so a real browser (Playwright) is required.</li>
<li><b>Infinite scroll.</b> Category pages show 12 products first. Each scroll down sends an XHR request to
<code>/v1/catalog/products?category_id=…&amp;page=N</code> and appends 12 more products.</li>
<li><b>Virtualized grid.</b> Rows that leave the screen are removed from the DOM. At any moment only ~3–6 rows exist
in the page, so the scraper must read cards continuously while scrolling.</li>
<li><b>Interactive UI elements.</b> A "confirm your delivery city" popup appears on the first visit, and the grid shows a
generic placeholder list before the category's own products arrive.</li>
</ul>
<p>We scraped five catalog categories: <i>Books, Toys and games, Video games and consoles, New Year goods,
Headphones and audio</i> (up to 150 products each). For every product we collect the name, category, product URL,
current price, old price (if discounted), price with cashback, price with Prime subscription, badges (discount %, "Хит"),
and the image URL. Prices are in tenge (₸) for the default delivery city, Almaty.</p>

<h2>3. Methodology</h2>
<p>The pipeline follows the classic <b>ETL</b> pattern, and every stage is a separate Python module and a separate Airflow task.
Stages exchange data through files, which makes each step easy to check and re-run on its own:</p>
<pre>marwin.kz ──(Playwright)──► data/raw_products.csv ──(pandas)──► data/clean_products.csv ──(sqlite3)──► data/output.db
            src/scraper.py                         src/cleaner.py                          src/loader.py
            Airflow task "scrape"        ──►       Airflow task "clean"           ──►      Airflow task "load"</pre>
<ul>
<li><b>Extract:</b> a headless Chromium browser controlled by Playwright opens each category, waits for dynamic content and scrolls.
Raw values are saved exactly as shown on the site (for example <code>"9&nbsp;850 ₸"</code>), so all transformations are visible in the cleaning step.</li>
<li><b>Transform:</b> pandas normalizes text, converts types, derives new fields, handles missing values, validates, and removes duplicates.
Every step logs the number of rows before and after.</li>
<li><b>Load:</b> the table is created from an explicit SQL schema file, and rows are inserted with an <i>upsert</i>
(<code>INSERT … ON CONFLICT DO UPDATE</code>), so daily runs and retries never create duplicates.</li>
<li><b>Orchestrate:</b> Airflow runs the three tasks in order once a day, retries failed tasks, and keeps a log for every task run.</li>
</ul>

<h2>4. Implementation</h2>
<h3>4.1 Scraping (src/scraper.py)</h3>
<p>Main techniques used to handle the dynamic content:</p>
<ul>
<li><b>Waiting for the right data, not for "network idle".</b> Analytics scripts keep the network busy, so
<code>wait_until="networkidle"</code> never finishes. Instead we open the page with <code>domcontentloaded</code> and wait for
the specific XHR response <code>/v1/catalog/products?category_id=…</code> with <code>page.expect_response()</code>.
This also skips the placeholder list that is shown before the real category data.</li>
<li><b>Scroll-and-collect loop for the virtualized grid.</b> After every scroll step we run JavaScript in the page that reads all
cards currently in the DOM and store them in a dictionary keyed by product URL. The dictionary removes repeats while scrolling.</li>
<li><b>Stable selectors.</b> CSS class names have build-hash prefixes (e.g. <code>f2EQvG_product-card__title</code>) that change after
each redeploy, so we use "contains" selectors like <code>[class*='product-card__title']</code> and <code>a[href^='/product/']</code>.</li>
<li><b>Popup handling.</b> The delivery-city popup is confirmed by clicking the "Да" button when it is visible.</li>
<li><b>Stall recovery.</b> The site's API sometimes answers slowly or an aborted request is not retried by the page. If no new
products appear for 20 seconds, the scraper reloads the page and continues (up to 3 reloads); products already collected are kept.
Each category also has up to 3 attempts in case of network errors.</li>
</ul>
{code("src/scraper.py", 50, 76)}
<div class="caption">Fragment 1. JavaScript executed in the browser to read the product cards.</div>

<h3>4.2 Cleaning and preprocessing (src/cleaner.py)</h3>
<ol>
<li><b>Text normalization:</b> Unicode NFC, non-breaking spaces (<code>\\xa0</code>) → regular spaces, repeated whitespace collapsed, values trimmed.</li>
<li><b>Type conversions:</b> price strings such as <code>"14&nbsp;453 ₸ с кешбеком"</code> → integer <code>14453</code>;
badge <code>"-41% | Хит"</code> → <code>discount_pct = 41</code> and <code>is_hit = 1</code>; timestamps → datetime.</li>
<li><b>Derived fields:</b> <code>product_id</code> from the URL suffix, absolute product URL, <code>brand</code> (text before ":",
which is the brand for goods and the author for books), <code>cashback_kzt = price − cashback price</code>, and the original image URL
decoded from the Next.js image proxy link.</li>
<li><b>Missing values:</b> rows without id, title or price are dropped; a missing old price means "no discount", so it stays
<code>NULL</code> and <code>discount_pct = 0</code>; if the badge is missing but both prices exist, the discount is calculated;
missing cashback or Prime prices stay <code>NULL</code> (not every product has these offers).</li>
<li><b>Validation:</b> price must be positive, old price must be larger than the current price, and cashback price must not exceed the price.</li>
<li><b>Unifying brand spellings:</b> the same brand is sometimes written differently (for example
<code>"HOUSE OF SEASONS"</code> / <code>"House of seasons"</code>, <code>"Christmas Deluxe"</code> / <code>"ChristmasDeLuxe"</code>).
Brands are grouped by a key (lowercase, without spaces and punctuation) and replaced by the most frequent spelling.</li>
<li><b>Removing duplicates:</b> the same product can appear in several categories (for example a LEGO set in both "Toys" and
"New Year goods"). We keep one row per <code>product_id</code>.</li>
</ol>
<p>Missing values in the raw data of the last run:</p>
{table(missing_tbl)}
<p>Example of one product before and after cleaning:</p>
{table(ex_raw, "kv")}
{table(ex_clean, "kv")}

<h3>4.3 Storage (sql/create_table.sql, src/loader.py)</h3>
<p>The table schema is stored in a separate SQL file and executed by the loader:</p>
{code("sql/create_table.sql")}
<p>The loader reads the clean CSV, converts pandas <code>NaN</code> to SQL <code>NULL</code>, and inserts all rows in one transaction
with <code>INSERT … ON CONFLICT(product_id) DO UPDATE</code>. Known products get updated prices, new products are added.</p>

<h3>4.4 Automation with Apache Airflow (airflow_dag.py)</h3>
<ul>
<li>Airflow 3.1.3 (Python 3.12), DAG id <code>marwin_products_pipeline</code>.</li>
<li>Three <code>PythonOperator</code> tasks: <code>scrape &gt;&gt; clean &gt;&gt; load</code>.</li>
<li><code>schedule="@daily"</code> (once every 24 hours), <code>catchup=False</code>, <code>max_active_runs=1</code>.</li>
<li><code>retries=2</code>, <code>retry_delay=5 min</code>, <code>execution_timeout=45 min</code> for every task.</li>
<li>Logging: each task writes start/finish markers (<code>=== STEP n/3 … ===</code>) and row counts; the last task writes
<code>=== PIPELINE OK ===</code>. Data is passed through files; XCom carries only the row counts.</li>
</ul>
{code("airflow_dag.py", 60, 82)}
<div class="caption">Fragment 2. DAG definition.</div>

<div class="page-break"></div>
<h2>5. Results</h2>
<h3>5.1 Airflow runs</h3>
<p>The DAG was run by the Airflow scheduler (<code>airflow standalone</code>). All runs finished with state <b>success</b>:
{n_sched} <i>scheduled</i> run(s) and {n_manual} <i>manual</i> runs. No task needed a retry.
The DAG itself is scheduled <code>@daily</code>; the extra runs on the same day were manual test triggers
(<code>airflow dags trigger</code>), which do not change the schedule. Before the last run the database file was reset, so the final table contains exactly the result of one run.</p>
<pre>{html.escape(runs_txt)}</pre>
<img src="{img('airflow_graph.png')}">
<div class="caption">Figure 1. DAG graph: scrape → clean → load.</div>
<img src="{img('airflow_grid.png')}">
<div class="caption">Figure 2. Grid view: all tasks of all runs are green (success), 0 failed tasks and 0 failed runs.</div>
<p>Key lines from the task logs of the last run (the full logs are in <code>logs_proof/</code>):</p>
<pre>{html.escape(key_log)}</pre>

<h3>5.2 Dataset</h3>
<p>One run collects about {len(raw)} raw rows and gives about {len(clean)} clean rows after removing cross-category duplicates.
The final <code>products</code> table contains <b>{total}</b> unique products. Because loading is an upsert, later daily runs
update the prices of known products and add new ones without creating duplicates.</p>
{table(by_cat)}
{bars}
<div class="caption">Figure 3. Number of products per category in the SQLite table.</div>
<p>Most frequent brands / authors:</p>
{table(brands)}
<p>Sample rows of the <code>products</code> table (the biggest discounts first, then random products without discount):</p>
{table(sample)}
<p>Observations: video games and toys are discounted most often and most deeply (average discount above 40%), while
headphones and New Year goods are rarely discounted. New Year goods are the cheapest category. LEGO is the most frequent brand.</p>

<h2>6. Conclusion</h2>
<p>We built a working end-to-end pipeline that collects product data from the dynamic website marwin.kz and stores it in SQLite every day.
The main difficulties were the dynamic behaviour of the site: JavaScript rendering, infinite scroll, the virtualized grid that removes
cards from the DOM, the placeholder list, the city popup, and occasional stalls of the site's loader. We solved them by waiting for the
specific XHR response, reading cards after every scroll step, using stable "contains" selectors, and reloading stalled pages.
The cleaning step turns raw strings into typed, validated, deduplicated data, and the upsert load makes daily runs safe.
Airflow runs the full chain once a day with retries and clear logs, and all recorded runs finished successfully.</p>
<p>Possible improvements: save price history in a separate table to track price changes over time, scrape more categories in parallel,
and add data quality checks (for example, alert if the number of products drops sharply).</p>
</body></html>"""

out_html = os.path.join(REPORT_DIR, "report.html")  # temporary, deleted after the PDF is built
with open(out_html, "w", encoding="utf-8") as f:
    f.write(HTML)

from playwright.sync_api import sync_playwright  # noqa: E402

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page()
    pg.goto("file://" + out_html)
    pg.pdf(path=os.path.join(REPORT_DIR, "Final_Project_Report.pdf"), format="A4", print_background=True,
           display_header_footer=True, header_template="<span></span>",
           footer_template="<div style='font-size:9px;width:100%;text-align:center'><span class='pageNumber'></span></div>",
           margin={"top": "18mm", "bottom": "18mm", "left": "18mm", "right": "18mm"})
    b.close()
print("report written")
