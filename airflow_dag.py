"""
Airflow DAG: marwin.kz  ->  scrape  ->  clean  ->  load (SQLite3)

Runs once a day (@daily), never more often (max_active_runs=1, catchup=False).
Every task has retries, and every step writes detailed logs
(row counts before/after each step) to the Airflow task log.

Data is passed between tasks as FILES (data/raw_products.csv ->
data/clean_products.csv -> data/output.db); XCom only carries row counts.
"""

import logging
import os
import sys
from datetime import datetime, timedelta

from airflow.sdk import DAG
from airflow.providers.standard.operators.python import PythonOperator

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

DATA_DIR = os.path.join(PROJECT_DIR, "data")
RAW_CSV = os.path.join(DATA_DIR, "raw_products.csv")
CLEAN_CSV = os.path.join(DATA_DIR, "clean_products.csv")
DB_PATH = os.path.join(DATA_DIR, "output.db")

log = logging.getLogger("marwin_pipeline")


# Heavy imports (playwright, pandas) happen inside the callables,
# so the scheduler can parse this file quickly.
def scrape_task(**context):
    from src.scraper import scrape
    log.info("=== STEP 1/3 SCRAPE: run %s ===", context["run_id"])
    n = scrape(RAW_CSV)
    log.info("=== STEP 1/3 SCRAPE finished: %d raw rows -> %s ===", n, RAW_CSV)
    return n


def clean_task(**context):
    from src.cleaner import clean
    raw_rows = context["ti"].xcom_pull(task_ids="scrape")
    log.info("=== STEP 2/3 CLEAN: input %s raw rows from %s ===", raw_rows, RAW_CSV)
    n = clean(RAW_CSV, CLEAN_CSV)
    log.info("=== STEP 2/3 CLEAN finished: %d clean rows -> %s ===", n, CLEAN_CSV)
    return n


def load_task(**context):
    from src.loader import load
    clean_rows = context["ti"].xcom_pull(task_ids="clean")
    log.info("=== STEP 3/3 LOAD: input %s clean rows from %s ===", clean_rows, CLEAN_CSV)
    n = load(CLEAN_CSV, DB_PATH)
    log.info("=== STEP 3/3 LOAD finished: table products has %d rows in %s ===", n, DB_PATH)
    log.info("=== PIPELINE OK: scrape -> clean -> load completed ===")
    return n


default_args = {
    "owner": "marwin-pipeline",
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "execution_timeout": timedelta(minutes=45),
}

with DAG(
    dag_id="marwin_products_pipeline",
    description="Scrape marwin.kz products with Playwright, clean them, load into SQLite",
    start_date=datetime(2026, 12, 1),
    schedule="@daily",          # at most once every 24 hours
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["scraping", "playwright", "sqlite", "final-project"],
) as dag:
    scrape_op = PythonOperator(task_id="scrape", python_callable=scrape_task)
    clean_op = PythonOperator(task_id="clean", python_callable=clean_task)
    load_op = PythonOperator(task_id="load", python_callable=load_task)

    scrape_op >> clean_op >> load_op
