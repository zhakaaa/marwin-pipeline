"""
Step 2 — Cleaning and preprocessing the raw marwin.kz data.

Input : data/raw_products.csv   (strings exactly as shown on the site)
Output: data/clean_products.csv (typed, normalized, deduplicated)

Cleaning steps (each one logs row counts):
  1. Normalize text fields   - Unicode NFC, non-breaking spaces -> spaces,
                               collapse repeated whitespace, strip.
  2. Type conversions        - "9 850 ₸" -> 9850 (int), "-20%" -> 20 (int),
                               "Хит" badge -> is_hit (0/1), timestamps -> datetime.
  3. Derived fields          - product_id from URL, absolute URL, brand/author,
                               cashback amount, original image URL.
  4. Handling missing values - rows without title/price/id are dropped;
                               no old price -> NULL and discount 0;
                               missing cashback/prime price stay NULL.
  5. Validation              - price must be > 0; old price must be > price.
     Brand unification       - "HOUSE OF SEASONS" / "House of seasons" -> one
                               spelling (the most frequent one).
  6. Removing duplicates     - the same product can appear in several
                               categories; keep one row per product_id.
"""

import logging
import os
import re
import unicodedata
from urllib.parse import parse_qs, unquote, urlparse

import pandas as pd

log = logging.getLogger(__name__)

BASE_URL = "https://www.marwin.kz"

CLEAN_COLUMNS = [
    "product_id", "title", "brand", "category", "price_kzt", "old_price_kzt",
    "discount_pct", "cashback_price_kzt", "cashback_kzt", "prime_price_kzt",
    "is_hit", "url", "image_url", "scraped_at",
]


def normalize_text(value):
    """NFC-normalize, replace non-breaking spaces, collapse whitespace."""
    if pd.isna(value):
        return None
    text = unicodedata.normalize("NFC", str(value))
    text = text.replace("\xa0", " ").replace(" ", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def parse_price(value):
    """'9 850 ₸' / '9 554 ₸ с кешбеком' -> 9850. Returns None if no number."""
    if value is None or pd.isna(value):
        return None
    m = re.search(r"\d[\d ]*", str(value))
    if not m:
        return None
    return int(m.group(0).replace(" ", ""))


def parse_discount(badges):
    """'-41% | Хит' -> 41. No percent badge -> None."""
    if badges is None or pd.isna(badges):
        return None
    m = re.search(r"-?\s*(\d{1,2})\s*%", str(badges))
    return int(m.group(1)) if m else None


def parse_is_hit(badges):
    return int(bool(badges) and not pd.isna(badges) and "хит" in str(badges).lower())


def product_id_from_url(url):
    """'/product/payday-3-ps5-29038' -> 29038 (numeric suffix of the slug)."""
    if url is None or pd.isna(url):
        return None
    m = re.search(r"-(\d+)/?$", str(url))
    return int(m.group(1)) if m else None


def extract_brand(title):
    """Text before the first colon: 'LEGO: Набор ...' -> 'LEGO',
    'Киз Д.: Цветы для Элджернона' -> 'Киз Д.' (author for books)."""
    if not title or ":" not in title:
        return None
    head = title.split(":", 1)[0].strip()
    return head if 0 < len(head) <= 60 else None


def original_image_url(src):
    """Next.js proxy '/_next/image?url=<encoded>&w=..' -> real media URL."""
    if src is None or pd.isna(src):
        return None
    parsed = urlparse(str(src))
    if "/_next/image" in parsed.path:
        inner = parse_qs(parsed.query).get("url")
        if inner:
            return unquote(inner[0])
    return str(src)


def clean(input_path, output_path):
    df = pd.read_csv(input_path, dtype=str)
    log.info("Loaded raw data: %d rows, %d columns", len(df), df.shape[1])
    log.info("Missing values in raw data:\n%s", df.isna().sum().to_string())

    # 1. Normalize text fields --------------------------------------------
    for col in df.columns:
        df[col] = df[col].map(normalize_text)
    log.info("[1] text normalized (NFC, nbsp, whitespace): %d rows", len(df))

    # 2. Type conversions --------------------------------------------------
    out = pd.DataFrame()
    out["product_id"] = df["url"].map(product_id_from_url).astype("Int64")
    out["title"] = df["title"]
    out["brand"] = df["title"].map(extract_brand)
    out["category"] = df["category"]
    out["price_kzt"] = df["price_text"].map(parse_price).astype("Int64")
    out["old_price_kzt"] = df["old_price_text"].map(parse_price).astype("Int64")
    out["discount_pct"] = df["badges_text"].map(parse_discount).astype("Int64")
    out["cashback_price_kzt"] = df["cashback_text"].map(parse_price).astype("Int64")
    out["prime_price_kzt"] = df["prime_text"].map(parse_price).astype("Int64")
    out["is_hit"] = df["badges_text"].map(parse_is_hit).astype("Int64")
    out["url"] = df["url"].map(lambda u: BASE_URL + u if u and u.startswith("/") else u)
    out["image_url"] = df["image_url"].map(original_image_url)
    out["scraped_at"] = pd.to_datetime(df["scraped_at"], utc=True, errors="coerce")
    log.info("[2] types converted (prices -> int KZT, discount -> int %, dates -> datetime)")

    # 3. Missing values ------------------------------------------------------
    before = len(out)
    out = out.dropna(subset=["product_id", "title", "price_kzt"])
    log.info("[3] dropped %d rows without id/title/price -> %d rows", before - len(out), len(out))

    # discount: if the badge is missing but both prices exist, compute it
    calc = ((out["old_price_kzt"] - out["price_kzt"]) * 100 / out["old_price_kzt"]).round()
    filled = out["discount_pct"].isna() & out["old_price_kzt"].notna()
    out.loc[filled, "discount_pct"] = calc[filled].astype("Int64")
    out["discount_pct"] = out["discount_pct"].fillna(0)            # no discount -> 0
    out["category"] = out["category"].fillna("Unknown")
    log.info("[3] discount computed for %d rows, missing discount -> 0", int(filled.sum()))

    # 4. Validation ----------------------------------------------------------
    before = len(out)
    out = out[out["price_kzt"] > 0]
    bad_old = out["old_price_kzt"].notna() & (out["old_price_kzt"] <= out["price_kzt"])
    out.loc[bad_old, "old_price_kzt"] = pd.NA
    bad_cb = out["cashback_price_kzt"].notna() & (out["cashback_price_kzt"] > out["price_kzt"])
    out.loc[bad_cb, "cashback_price_kzt"] = pd.NA
    out["cashback_kzt"] = (out["price_kzt"] - out["cashback_price_kzt"]).astype("Int64")
    log.info("[4] validation: removed %d non-positive prices, nulled %d bad old prices, "
             "%d bad cashback prices", before - len(out), int(bad_old.sum()), int(bad_cb.sum()))

    # 4b. Unify brand spellings: "HOUSE OF SEASONS" / "House of seasons" and
    # "Christmas Deluxe" / "ChristmasDeLuxe" are the same brand. Group by a key
    # (lowercase, no spaces/punctuation) and use the most frequent spelling.
    key = out["brand"].str.lower().str.replace(r"[\W_]+", "", regex=True)
    canonical = (out.assign(_key=key).dropna(subset=["brand"])
                 .groupby("_key")["brand"].agg(lambda s: s.value_counts().index[0]))
    unified = key.map(canonical)
    changed = int((unified.notna() & (unified != out["brand"])).sum())
    out["brand"] = unified.where(unified.notna(), out["brand"])
    log.info("[4] brand spellings unified: %d values changed, %d distinct brands",
             changed, out["brand"].nunique())

    # 5. Duplicates ----------------------------------------------------------
    before = len(out)
    out = out.drop_duplicates(subset=["product_id"], keep="first")
    log.info("[5] removed %d duplicate products (same item in several categories) -> %d rows",
             before - len(out), len(out))

    out = out[CLEAN_COLUMNS].sort_values("product_id").reset_index(drop=True)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    out.to_csv(output_path, index=False)

    log.info("Missing values after cleaning:\n%s", out.isna().sum().to_string())
    log.info("Rows per category:\n%s", out["category"].value_counts().to_string())
    log.info("CLEAN DONE: %d clean rows saved to %s", len(out), output_path)
    if len(out) < 200:
        raise RuntimeError(f"Only {len(out)} clean rows, expected at least 200")
    return len(out)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    clean(os.path.join(root, "data", "raw_products.csv"),
          os.path.join(root, "data", "clean_products.csv"))
