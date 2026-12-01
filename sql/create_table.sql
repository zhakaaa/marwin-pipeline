-- Schema of data/output.db (SQLite3)
-- One row per marwin.kz product. Prices are in Kazakhstani tenge (KZT),
-- shown for delivery city Almaty (city_id = 2).

CREATE TABLE IF NOT EXISTS products (
    product_id          INTEGER PRIMARY KEY,          -- numeric id from the product URL
    title               TEXT    NOT NULL,             -- product name (normalized)
    brand               TEXT,                         -- brand or author (text before ':'), NULL if none
    category            TEXT    NOT NULL,             -- catalog category it was scraped from
    price_kzt           INTEGER NOT NULL CHECK (price_kzt > 0),   -- current price
    old_price_kzt       INTEGER,                      -- price before discount, NULL if no discount
    discount_pct        INTEGER NOT NULL DEFAULT 0 CHECK (discount_pct BETWEEN 0 AND 100),
    cashback_price_kzt  INTEGER,                      -- price after bonus cashback
    cashback_kzt        INTEGER,                      -- cashback amount = price - cashback price
    prime_price_kzt     INTEGER,                      -- price with Marwin Prime subscription
    is_hit              INTEGER NOT NULL DEFAULT 0 CHECK (is_hit IN (0, 1)),  -- "Хит" badge
    url                 TEXT    NOT NULL UNIQUE,      -- product page
    image_url           TEXT,                         -- main product image
    scraped_at          TEXT    NOT NULL,             -- UTC time of the scrape (ISO 8601)
    loaded_at           TEXT    NOT NULL DEFAULT (datetime('now'))  -- UTC time of the load
);

CREATE INDEX IF NOT EXISTS idx_products_category ON products (category);
CREATE INDEX IF NOT EXISTS idx_products_price    ON products (price_kzt);
