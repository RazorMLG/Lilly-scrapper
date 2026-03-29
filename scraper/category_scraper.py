"""
Category scraper: handles pagination and product URL collection.
"""
from __future__ import annotations

import re
import time
import random
from urllib.parse import urljoin, urlparse, urlunparse, urlencode, parse_qs

import requests
from bs4 import BeautifulSoup

from . import config


def fetch_page(session: requests.Session, url: str) -> BeautifulSoup | None:
    """
    GET *url* with retry/backoff.

    Returns a BeautifulSoup object on HTTP 200, or None on permanent failure
    (404) or after exhausting all retries.

    Note: 403 is treated as retryable because cloudscraper may need a second
    attempt after solving the Cloudflare JS challenge internally.
    """
    for attempt in range(config.MAX_RETRIES + 1):
        try:
            resp = session.get(url, timeout=config.REQUEST_TIMEOUT)
            if resp.status_code == 200:
                return BeautifulSoup(resp.text, "lxml")
            if resp.status_code == 404:
                print(f"  [warn] HTTP 404 (not found) — {url}")
                return None
            if resp.status_code == 403:
                print(f"  [warn] HTTP 403 on attempt {attempt + 1} — Cloudflare block, retrying...")
            else:
                print(f"  [warn] HTTP {resp.status_code} on attempt {attempt + 1} — {url}")
        except requests.RequestException as exc:
            print(f"  [warn] Request error on attempt {attempt + 1}: {exc}")

        if attempt < config.MAX_RETRIES:
            wait = config.BACKOFF_BASE ** (attempt + 1)
            time.sleep(wait)

    print(f"  [error] Gave up after {config.MAX_RETRIES} retries — {url}")
    print("  [hint]  If you're consistently seeing 403s, run from a residential IP "
          "or configure a proxy (see README).")
    return None


def _page_url(base_url: str, page_num: int) -> str:
    """Return the URL for *page_num* of a category (uses ?p= parameter)."""
    if page_num <= 1:
        return base_url
    # Preserve any existing query params and set/override p=
    parsed = urlparse(base_url)
    params = parse_qs(parsed.query, keep_blank_values=True)
    params["p"] = [str(page_num)]
    # flatten single-value lists
    flat_params = {k: v[0] for k, v in params.items()}
    new_query = urlencode(flat_params)
    return urlunparse(parsed._replace(query=new_query))


def get_total_pages(soup: BeautifulSoup, category_url: str, session: requests.Session) -> int:
    """
    Detect the total number of pages in a category listing.

    Strategy (tried in order):
    1. Look for a last-page link in the pagination widget using TOTAL_PAGES_SELECTORS.
    2. Parse a toolbar amount string like "1-36 of 187 products".
    3. Default to 1 if neither works.
    """
    # Strategy 1: last pagination link
    for selector in config.TOTAL_PAGES_SELECTORS:
        try:
            el = soup.select_one(selector)
            if el:
                # The element may have text like "12" or href like "?p=12"
                text = el.get_text(strip=True)
                if text.isdigit():
                    return int(text)
                href = el.get("href", "")
                m = re.search(r"[?&]p=(\d+)", href)
                if m:
                    return int(m.group(1))
        except Exception:
            pass

    # Strategy 2: toolbar amount text — e.g. "1-36 of 187 Products"
    try:
        toolbar = soup.select_one(config.TOOLBAR_AMOUNT_SELECTOR)
        if toolbar:
            text = toolbar.get_text(" ", strip=True)
            # patterns: "1-36 of 187" or "Showing 1-36 of 187"
            m = re.search(r"(\d+)\s*-\s*(\d+)\s+of\s+(\d+)", text, re.IGNORECASE)
            if not m:
                # Serbian: "Prikaz 1-36 od 187"
                m = re.search(r"(\d+)\s*-\s*(\d+)\s+od\s+(\d+)", text, re.IGNORECASE)
            if m:
                per_page = int(m.group(2))
                total = int(m.group(3))
                if per_page > 0:
                    import math
                    return math.ceil(total / per_page)
    except Exception:
        pass

    # Strategy 3: count all pagination page links
    try:
        page_links = soup.select(".pages a.page, .pages ol li.item a")
        numbers = []
        for a in page_links:
            t = a.get_text(strip=True)
            if t.isdigit():
                numbers.append(int(t))
        if numbers:
            return max(numbers)
    except Exception:
        pass

    return 1


def _try_selectors(soup: BeautifulSoup, selectors: list[str]):
    """Return the first non-None result of soup.select_one() across *selectors*."""
    for sel in selectors:
        try:
            el = soup.select_one(sel)
            if el:
                return el
        except Exception:
            pass
    return None


def extract_product_links(soup: BeautifulSoup) -> list[str]:
    """
    Extract all product detail page URLs from a category listing page soup.
    Returns absolute URLs.
    """
    urls: list[str] = []

    # Find product item containers first, then extract link within each
    items = []
    for sel in config.PRODUCT_ITEM_SELECTORS:
        try:
            found = soup.select(sel)
            if found:
                items = found
                break
        except Exception:
            pass

    if items:
        for item in items:
            link = None
            for sel in config.PRODUCT_LINK_SELECTORS:
                try:
                    link = item.select_one(sel)
                    if link:
                        break
                except Exception:
                    pass
            if link and link.get("href"):
                href = link["href"]
                full = urljoin(config.BASE_URL, href)
                if full not in urls:
                    urls.append(full)
    else:
        # Fallback: find all links that look like product URLs
        # Magento product URLs typically end with a numeric ID or .html
        for a in soup.find_all("a", href=True):
            href = a["href"]
            full = urljoin(config.BASE_URL, href)
            parsed = urlparse(full)
            # Must be on lilly.rs, have a non-trivial path, not be a category/filter link
            if (
                "lilly.rs" in parsed.netloc
                and len(parsed.path.strip("/").split("/")) >= 1
                and parsed.path != "/"
                and not any(x in parsed.query for x in ["cat=", "price=", "p="])
                and re.search(r"-\d{4,}", parsed.path)  # numeric ID at end
            ):
                if full not in urls:
                    urls.append(full)

    return urls


def scrape_category(
    session: requests.Session,
    category_url: str,
    verbose: bool = True,
) -> list[str]:
    """
    Scrape all product URLs from *category_url*, following pagination.

    Prints progress if *verbose* is True.
    Returns a deduplicated list of absolute product URLs.
    """
    if verbose:
        print(f"Fetching category: {category_url}")

    soup = fetch_page(session, category_url)
    if soup is None:
        print(f"[error] Could not fetch category page: {category_url}")
        return []

    total_pages = get_total_pages(soup, category_url, session)
    if verbose:
        print(f"Detected {total_pages} page(s) in this category.")

    all_urls: list[str] = []
    seen: set[str] = set()

    def _add_links(links: list[str]) -> None:
        for url in links:
            if url not in seen:
                seen.add(url)
                all_urls.append(url)

    # Page 1 already fetched
    links = extract_product_links(soup)
    _add_links(links)
    if verbose:
        print(f"  Page 1/{total_pages}: found {len(links)} products")

    for page_num in range(2, total_pages + 1):
        # Polite delay
        delay = random.uniform(*config.REQUEST_DELAY)
        time.sleep(delay)

        page_url = _page_url(category_url, page_num)
        if verbose:
            print(f"  Scraping page {page_num}/{total_pages}...")

        page_soup = fetch_page(session, page_url)
        if page_soup is None:
            print(f"  [warn] Skipping page {page_num} — could not fetch.")
            continue

        links = extract_product_links(page_soup)
        _add_links(links)
        if verbose:
            print(f"  Page {page_num}/{total_pages}: found {len(links)} products "
                  f"({len(all_urls)} total so far)")

    if verbose:
        print(f"Category scrape complete. {len(all_urls)} unique product URLs collected.")

    return all_urls
