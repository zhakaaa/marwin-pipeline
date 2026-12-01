"""
Step 1 — Scraping marwin.kz with Playwright.

Marwin.kz is a Next.js single-page app. Category pages:
  * render product cards only after JavaScript runs (the raw HTML has no products);
  * load more products on scroll (infinite scroll, each scroll triggers an XHR
    to /v1/catalog/products?page=N);
  * use a *virtualized* grid: rows that scroll out of view are removed from the DOM.

Because of the virtualized grid we cannot read all cards once at the end.
We scroll step by step and, after every step, read the cards that are
currently in the DOM, storing them in a dict keyed by product URL.

The output is the RAW data (strings exactly as shown on the site, e.g.
"9 850 ₸") saved to data/raw_products.csv. All cleaning happens in cleaner.py.
"""

import csv
import logging
import os
import time
from datetime import datetime, timezone

log = logging.getLogger(__name__)

BASE_URL = "https://www.marwin.kz"

# Category slugs taken from the site's main menu.
CATEGORIES = [
    "knigi-32627",                 # Books
    "igrushki-i-igry-32632",       # Toys and games
    "videoigry-i-konsoli-32532",   # Video games and consoles
    "tovary-dlya-novogo-goda-32727",  # New Year goods (overlaps other categories)
    "naushniki-i-audiotehnika-32610",  # Headphones and audio
]

MAX_PER_CATEGORY = 150     # stop a category after this many products
MAX_RELOADS = 3            # reload a stalled page at most N times
IDLE_TIMEOUT_S = 20        # reload if no new products appear for N seconds
                           # (the site's API sometimes answers in 5-10 s)
SCROLL_PAUSE_MS = 1500

RAW_FIELDS = [
    "category", "title", "url", "price_text", "old_price_text",
    "cashback_text", "prime_text", "badges_text", "image_url", "scraped_at",
]

# JavaScript run inside the page: reads every product card currently in the DOM.
# Selectors use "contains" ([class*=...]) because the class prefixes are
# build hashes (e.g. "f2EQvG_") that change when the site is redeployed.
EXTRACT_CARDS_JS = """
() => {
  const q = (root, sel) => {
    const el = root.querySelector(sel);
    return el ? (el.innerText || el.textContent || "").trim() || null : null;
  };
  // Only cards inside the main product grid (not the "recommended" carousel).
  const cards = document.querySelectorAll("[class*='product-grid-section__item']");
  return [...cards].map(card => {
    const link = card.querySelector("a[href^='/product/']");
    const img = card.querySelector("img");
    const badges = [...card.querySelectorAll("[class*='product-card__badges'] *")]
      .map(b => (b.innerText || b.textContent || "").trim()).filter(t => t);
    return {
      title: q(card, "[class*='product-card__title']"),
      url: link ? link.getAttribute("href") : null,
      price_text: q(card, "[class*='product-card__price-current']"),
      old_price_text: q(card, "[class*='product-card__price-original']"),
      cashback_text: q(card, "[class*='product-card__bonus']"),
      prime_text: q(card, "[class*='prime-text--full']"),
      badges_text: [...new Set(badges)].join(" | ") || null,
      image_url: img ? (img.getAttribute("src") || null) : null,
    };
  });
}
"""


def dismiss_city_popup(page):
    """On the first visit the site asks to confirm the delivery city
    ("Алматы? Да / Нет, другой"). The popup can block scrolling, so accept it."""
    try:
        btn = page.get_by_role("button", name="Да", exact=True)
        if btn.count() and btn.first.is_visible():
            btn.first.click(timeout=3000)
            log.info("  city popup confirmed")
            page.wait_for_timeout(500)
    except Exception as e:
        log.debug("no city popup: %s", e)


def open_category(page, url):
    """Load a category page and wait until its own products are rendered."""
    # Do NOT wait for "networkidle": analytics scripts keep the network busy.
    # The grid first shows a generic placeholder list; the real category
    # products arrive with the XHR /v1/catalog/products?category_id=...
    # so we wait for that response before reading any cards.
    with page.expect_response(
        lambda r: "/v1/catalog/products?" in r.url and "category_id=" in r.url,
        timeout=60_000,
    ):
        page.goto(url, wait_until="domcontentloaded", timeout=60_000)
    page.wait_for_timeout(1500)  # let React render the new cards
    dismiss_city_popup(page)
    page.wait_for_selector("[class*='product-grid-section__item']", timeout=30_000)


def scrape_category(page, slug):
    """Scroll one category page and collect product cards. Returns list of dicts."""
    url = f"{BASE_URL}/{slug}"
    log.info("Opening category %s", url)
    open_category(page, url)
    # Category name = last breadcrumb item (fallback: the slug).
    crumbs = page.eval_on_selector_all(
        "[class*='breadcrumb'] a, [class*='breadcrumb'] span",
        "els => els.map(e => e.innerText.trim()).filter(t => t && t !== '›')")
    category_name = crumbs[-1] if crumbs else slug

    products = {}
    step = 0
    reloads = 0
    last_growth = time.monotonic()
    while len(products) < MAX_PER_CATEGORY:
        before = len(products)
        for card in page.evaluate(EXTRACT_CARDS_JS):
            if card["url"] and card["url"] not in products:
                card["category"] = category_name
                products[card["url"]] = card
        step += 1
        idle = len(products) == before
        if not idle:
            last_growth = time.monotonic()
        elif time.monotonic() - last_growth > IDLE_TIMEOUT_S:
            # The site's loader sometimes gets stuck (an aborted XHR is not retried).
            if reloads >= MAX_RELOADS:
                log.warning("  [%s] still stuck after %d reloads, stopping", slug, reloads)
                break
            reloads += 1
            log.warning("  [%s] no new products for %ss -> reload #%d",
                        slug, IDLE_TIMEOUT_S, reloads)
            open_category(page, url)  # products collected so far are kept
            last_growth = time.monotonic()
            continue
        log.info("  [%s] scroll %d: %d products collected", slug, step, len(products))
        # Scroll down -> the site requests the next page of products via XHR.
        page.mouse.move(700, 450)
        if idle:
            # Nothing new yet: bring the last card into view, then go a bit up
            # and down so the infinite-scroll trigger re-enters the viewport.
            page.evaluate("""() => {
              const items = document.querySelectorAll("[class*='product-grid-section__item']");
              if (items.length) items[items.length - 1].scrollIntoView({block: 'end'});
            }""")
            page.mouse.wheel(0, -800)
            page.wait_for_timeout(500)
            page.keyboard.press("End")
        else:
            page.mouse.wheel(0, 1500)
        page.wait_for_timeout(SCROLL_PAUSE_MS)

    log.info("Category '%s' done: %d products", category_name, len(products))
    return list(products.values())[:MAX_PER_CATEGORY]


def scrape(output_path, categories=CATEGORIES, headless=True):
    """Scrape all categories and write the raw CSV. Returns number of rows."""
    from playwright.sync_api import sync_playwright

    scraped_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rows = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        for slug in categories:
            for attempt in range(1, 4):
                # fresh page per category so no state leaks between categories
                page = browser.new_page(locale="ru-RU", viewport={"width": 1400, "height": 900})
                try:
                    items = scrape_category(page, slug)
                    break
                except Exception as e:  # network hiccup -> retry the category
                    log.warning("Category %s failed (attempt %d): %s", slug, attempt, e)
                    time.sleep(5)
                finally:
                    page.close()
            else:
                items = []
            for it in items:
                it["scraped_at"] = scraped_at
            rows.extend(items)
        browser.close()

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=RAW_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    log.info("SCRAPE DONE: %d raw rows saved to %s", len(rows), output_path)
    if len(rows) < 200:
        raise RuntimeError(f"Only {len(rows)} rows scraped, expected at least 200")
    return len(rows)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    scrape(os.path.join(root, "data", "raw_products.csv"))
