"""
Step 3 — Loading the cleaned dataset into SQLite3.

Input : data/clean_products.csv
Schema: sql/create_table.sql (table `products`, product_id is the PRIMARY KEY)
Output: data/output.db

The load is an UPSERT (INSERT ... ON CONFLICT DO UPDATE), so running the
pipeline every day (or retrying a task) updates prices of known products
and adds new ones, without creating duplicate rows.
"""

import logging
import os
import sqlite3

import pandas as pd

log = logging.getLogger(__name__)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA_PATH = os.path.join(ROOT, "sql", "create_table.sql")

COLUMNS = [
    "product_id", "title", "brand", "category", "price_kzt", "old_price_kzt",
    "discount_pct", "cashback_price_kzt", "cashback_kzt", "prime_price_kzt",
    "is_hit", "url", "image_url", "scraped_at",
]


def create_table(conn):
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        conn.executescript(f.read())
    log.info("Table `products` is ready (schema: %s)", SCHEMA_PATH)


def to_python(value):
    """pandas NA/NaN -> None (SQL NULL), numpy numbers -> plain int."""
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def load(input_path, db_path):
    df = pd.read_csv(input_path)
    log.info("Loaded clean data: %d rows", len(df))
    rows = [tuple(to_python(v) for v in rec) for rec in df[COLUMNS].itertuples(index=False)]

    placeholders = ", ".join("?" for _ in COLUMNS)
    updates = ", ".join(f"{c} = excluded.{c}" for c in COLUMNS if c != "product_id")
    sql = (f"INSERT INTO products ({', '.join(COLUMNS)}) VALUES ({placeholders}) "
           f"ON CONFLICT(product_id) DO UPDATE SET {updates}, loaded_at = datetime('now')")

    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        create_table(conn)
        before = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        with conn:  # one transaction: all rows or nothing
            conn.executemany(sql, rows)
        after = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        log.info("Upserted %d rows: table had %d rows, now %d (%d new)",
                 len(rows), before, after, after - before)

        stats = conn.execute(
            "SELECT category, COUNT(*), ROUND(AVG(price_kzt)), SUM(discount_pct > 0) "
            "FROM products GROUP BY category ORDER BY 2 DESC").fetchall()
        log.info("Rows per category in DB (category, count, avg price KZT, discounted):")
        for s in stats:
            log.info("   %s", s)
    finally:
        conn.close()

    log.info("LOAD DONE: SELECT COUNT(*) FROM products = %d (%s)", after, db_path)
    return after


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load(os.path.join(ROOT, "data", "clean_products.csv"),
         os.path.join(ROOT, "data", "output.db"))
