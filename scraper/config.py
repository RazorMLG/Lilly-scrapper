"""
Configuration: base URL, request settings, category mappings, CSS selectors.
"""
from __future__ import annotations

import requests
import cloudscraper

BASE_URL = "https://www.lilly.rs"

# Request settings
REQUEST_DELAY = (1.0, 2.0)   # (min, max) seconds — random uniform between these
MAX_RETRIES = 3
BACKOFF_BASE = 2              # seconds; attempt N waits BACKOFF_BASE**N seconds
REQUEST_TIMEOUT = 15          # seconds per request
OUTPUT_DIR = "output"

# ---------------------------------------------------------------------------
# Category name → URL path mapping (relative to BASE_URL)
# ---------------------------------------------------------------------------
CATEGORY_MAP: dict[str, str] = {
    "moisturizer":   "/nega-lica/hidratantne-kreme",
    "shampoo":       "/nega-kose/samponi",
    "cleanser":      "/nega-lica/cistaci-za-lice",
    "serum":         "/nega-lica/serumi",
    "sunscreen":     "/nega-lica/zastita-od-sunca",
    "conditioner":   "/nega-kose/regeneratori",
    "foundation":    "/sminkanje/puder",
    "lipstick":      "/sminkanje/ruzevi-za-usne",
    "eye-cream":     "/nega-lica/kreme-za-oci",
    "body-lotion":   "/nega-tela/losioni-za-telo",
    "face-mask":     "/nega-lica/maske-za-lice",
    "toner":         "/nega-lica/toneri",
    "eye-makeup":    "/sminkanje/oci",
    "perfume":       "/parfemi",
    "deodorant":     "/dezodoransi",
}

# ---------------------------------------------------------------------------
# HTTP headers — mimics a real Chrome browser to avoid 403 blocks
# ---------------------------------------------------------------------------
HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;"
        "q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8"
    ),
    "Accept-Language": "sr-RS,sr;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Cache-Control": "max-age=0",
}


def make_session() -> requests.Session:
    """
    Return a cloudscraper session pre-configured with browser-like headers.

    cloudscraper is a drop-in requests.Session replacement that automatically
    handles Cloudflare's anti-bot JS challenge and sets the cf_clearance cookie,
    which is required to access lilly.rs from non-residential IPs.
    """
    session = cloudscraper.create_scraper(
        browser={
            "browser": "chrome",
            "platform": "windows",
            "mobile": False,
        }
    )
    # Override Accept-Language to look like a Serbian visitor
    session.headers.update({
        "Accept-Language": HEADERS["Accept-Language"],
        "Cache-Control": HEADERS["Cache-Control"],
    })
    return session


# ---------------------------------------------------------------------------
# CSS selector fallback lists — tried in order; first match wins
# ---------------------------------------------------------------------------

# Category/listing page
PRODUCT_ITEM_SELECTORS: list[str] = [
    "li.item.product.product-item",
    "li.product-item",
    ".products-grid .item",
    ".products-list .item",
    "div.product-item",
]

PRODUCT_LINK_SELECTORS: list[str] = [
    "a.product-item-photo",
    ".product-item-name a",
    "a.product-item-link",
    ".product-item-info a",
    "h2.product-name a",
    "a[href*='/'][title]",
]

PRICE_LISTING_SELECTORS: list[str] = [
    ".special-price .price",
    ".price-box .price",
    ".price",
]

NEXT_PAGE_SELECTORS: list[str] = [
    ".pages a.next",
    "a[title='Napred']",
    "a[title='Next']",
    ".action.next",
    "li.next a",
    "a.next",
    "[data-role='next-page']",
]

TOTAL_PAGES_SELECTORS: list[str] = [
    ".pages ol li.item:last-child a",
    ".pages .page a:last-of-type",
    ".pages a.page:last-of-type",
    ".pagination li:last-child a",
]

TOOLBAR_AMOUNT_SELECTOR = ".toolbar-amount"

# Product detail page
DETAIL_NAME_SELECTORS: list[str] = [
    "h1.page-title span",
    "h1[itemprop='name']",
    "h1.product-name",
    "h1.page-title",
    "h1",
]

DETAIL_BRAND_SELECTORS: list[str] = [
    "[itemprop='brand'] [itemprop='name']",
    "[itemprop='brand']",
    ".product-brand",
    ".product-brand-name",
    "a.product-brand",
    ".brand",
    "th:contains('Brend') + td",
    "th:contains('Brand') + td",
    "td[data-th='Brend']",
    "td[data-th='Brand']",
]

DETAIL_PRICE_SELECTORS: list[str] = [
    "[data-price-type='finalPrice'] .price",
    ".special-price .price",
    ".price-box .price",
    ".product-info-price .price",
    "[itemprop='price']",
    ".price",
]

DETAIL_OLD_PRICE_SELECTORS: list[str] = [
    ".old-price .price",
    ".regular-price .price",
    "[data-price-type='oldPrice'] .price",
    ".price-box .old-price",
]

DETAIL_DESC_SELECTORS: list[str] = [
    "[itemprop='description']",
    "#description .value",
    ".product-description",
    "#product-description",
    ".product.attribute.description .value",
    ".product.attribute.overview .value",
    "[data-th='Opis']",
]

DETAIL_IMAGE_SELECTORS: list[str] = [
    "img.gallery-placeholder__image",
    ".product-media img.photo",
    ".product.media img",
    "img[itemprop='image']",
    ".fotorama__img",
    ".gallery-placeholder img",
    ".product-image-photo",
]

# Text keywords used to locate the ingredients section (case-insensitive)
DETAIL_INGREDIENT_KEYWORDS: list[str] = [
    "sastojci",
    "ingredients",
    "inci",
    "kompozicija",
    "sastav",
    "formula",
]

# Text keywords used to locate the volume/size attribute
DETAIL_VOLUME_KEYWORDS: list[str] = [
    "zapremina",
    "volumen",
    "volume",
    "size",
    "količina",
    "ml",
    "g",
    "gr",
    "sadržaj",
    "neto masa",
]
