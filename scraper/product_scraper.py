"""
Product detail scraper: extracts structured data from individual product pages.
"""
from __future__ import annotations

import re
import time
import random
from dataclasses import dataclass, field, asdict
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, Tag

from . import config
from .category_scraper import fetch_page


@dataclass
class ProductData:
    """All fields extracted from a single product detail page."""
    name: str
    brand: str | None
    price_rsd: str | None          # final / sale price
    regular_price_rsd: str | None  # original price when on sale, else None
    description: str | None
    ingredients: str | None
    volume_size: str | None
    product_url: str
    image_url: str | None

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _try_selectors(soup: BeautifulSoup | Tag, selectors: list[str]) -> Tag | None:
    """Return first non-None result of soup.select_one() across *selectors*."""
    for sel in selectors:
        try:
            el = soup.select_one(sel)
            if el:
                return el
        except Exception:
            pass
    return None


def _extract_text(soup: BeautifulSoup | Tag, selectors: list[str]) -> str | None:
    """Try each selector; return stripped inner text of first match, or None."""
    el = _try_selectors(soup, selectors)
    if el:
        text = el.get_text(" ", strip=True)
        return text if text else None
    return None


def _clean_price(raw: str) -> str | None:
    """Strip whitespace/non-breaking spaces and normalise a price string."""
    if not raw:
        return None
    # Remove non-breaking space and other weird whitespace
    cleaned = raw.replace("\xa0", " ").replace("\u202f", " ").strip()
    # Collapse multiple spaces
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned if cleaned else None


def _extract_price(soup: BeautifulSoup, selectors: list[str]) -> str | None:
    """Extract and clean a price text from *selectors*."""
    el = _try_selectors(soup, selectors)
    if el:
        return _clean_price(el.get_text(" ", strip=True))
    # Fallback: look for [data-price-amount] attribute
    for attr_el in soup.select("[data-price-amount]"):
        amount = attr_el.get("data-price-amount")
        if amount:
            try:
                return f"{float(amount):,.2f} RSD"
            except ValueError:
                pass
    return None


def _find_ingredients(soup: BeautifulSoup) -> str | None:
    """
    Search the page for an ingredients section.

    Heuristic: find any element whose text label contains one of the ingredient
    keywords, then return the sibling/child text.
    """
    keywords = config.DETAIL_INGREDIENT_KEYWORDS

    # Strategy 1: product attribute rows — <tr> or <div> with label/value pairs
    # Magento renders additional attributes in a table with data-th attributes
    for td in soup.select("td[data-th]"):
        label = td.get("data-th", "").lower()
        if any(kw in label for kw in keywords):
            text = td.get_text(" ", strip=True)
            if text:
                return text

    # Strategy 2: look for heading/label elements followed by text
    for tag in soup.find_all(["th", "dt", "strong", "b", "h2", "h3", "h4", "label", "span", "div"]):
        tag_text = tag.get_text(strip=True).lower()
        if any(kw in tag_text for kw in keywords) and len(tag_text) < 60:
            # Found the label; get value from sibling or parent
            # Try next sibling
            sibling = tag.find_next_sibling()
            if sibling:
                text = sibling.get_text(" ", strip=True)
                if text and len(text) > 10:
                    return text
            # Try parent's text (excluding the label itself)
            parent = tag.parent
            if parent:
                # Remove the label text and get the rest
                full = parent.get_text(" ", strip=True)
                stripped = full.replace(tag.get_text(strip=True), "", 1).strip(" :.-")
                if stripped and len(stripped) > 10:
                    return stripped

    # Strategy 3: look for an accordion / tab section whose title matches
    for section in soup.select(".data.item.content, .product.attribute, [id*='ingredient'], [class*='ingredient']"):
        text = section.get_text(" ", strip=True)
        text_lower = text.lower()
        if any(kw in text_lower for kw in keywords):
            return text

    return None


def _find_volume(soup: BeautifulSoup) -> str | None:
    """
    Search the page for a volume/size attribute.
    """
    keywords = config.DETAIL_VOLUME_KEYWORDS

    # Strategy 1: Magento attribute table cells
    for td in soup.select("td[data-th]"):
        label = td.get("data-th", "").lower()
        if any(kw in label for kw in keywords):
            text = td.get_text(" ", strip=True)
            if text:
                return text

    # Strategy 2: label/dt elements
    for tag in soup.find_all(["th", "dt", "strong", "b", "label", "span"]):
        tag_text = tag.get_text(strip=True).lower()
        if any(kw == tag_text or tag_text.startswith(kw) for kw in keywords) and len(tag_text) < 40:
            sibling = tag.find_next_sibling()
            if sibling:
                text = sibling.get_text(" ", strip=True)
                if text:
                    return text
            parent = tag.parent
            if parent:
                full = parent.get_text(" ", strip=True)
                stripped = full.replace(tag.get_text(strip=True), "", 1).strip(" :.-")
                if stripped:
                    return stripped

    # Strategy 3: look for a pattern like "250 ml" or "50g" in the product title / subtitle
    title_el = _try_selectors(soup, config.DETAIL_NAME_SELECTORS)
    if title_el:
        title_text = title_el.get_text(" ", strip=True)
        m = re.search(r"\b(\d+(?:[.,]\d+)?\s*(?:ml|g|gr|kg|l|oz|fl\.?\s*oz))\b", title_text, re.IGNORECASE)
        if m:
            return m.group(1)

    return None


def _extract_brand(soup: BeautifulSoup) -> str | None:
    """Extract brand with multiple fallback strategies."""
    # Strategy 1: standard selectors
    text = _extract_text(soup, config.DETAIL_BRAND_SELECTORS)
    if text:
        return text

    # Strategy 2: look for a "Brend" / "Brand" label in attribute table
    for tag in soup.find_all(["th", "dt", "strong", "b", "label", "span", "td"]):
        tag_text = tag.get_text(strip=True).lower()
        if tag_text in ("brend", "brand", "marka", "proizvođač", "manufacturer"):
            sibling = tag.find_next_sibling()
            if sibling:
                t = sibling.get_text(" ", strip=True)
                if t:
                    return t

    # Strategy 3: breadcrumb — brand is often the second or third crumb
    breadcrumb = soup.select(".breadcrumbs li, nav.breadcrumb li, .breadcrumb li")
    if len(breadcrumb) >= 2:
        # Second item is typically the brand
        candidate = breadcrumb[1].get_text(strip=True)
        if candidate and candidate.lower() not in ("home", "početna", ""):
            return candidate

    return None


def _extract_image(soup: BeautifulSoup) -> str | None:
    """Extract the main product image URL."""
    # Strategy 1: CSS selectors
    el = _try_selectors(soup, config.DETAIL_IMAGE_SELECTORS)
    if el:
        src = el.get("src") or el.get("data-src") or el.get("data-original")
        if src:
            return urljoin(config.BASE_URL, src)

    # Strategy 2: Open Graph image
    og = soup.select_one("meta[property='og:image']")
    if og and og.get("content"):
        return og["content"]

    # Strategy 3: first product-area image
    for img in soup.select(".product-media img, .gallery img, .product img"):
        src = img.get("src") or img.get("data-src")
        if src and not src.endswith(".gif"):
            return urljoin(config.BASE_URL, src)

    return None


def _extract_description(soup: BeautifulSoup) -> str | None:
    """Extract product description, stripping HTML tags."""
    el = _try_selectors(soup, config.DETAIL_DESC_SELECTORS)
    if el:
        text = el.get_text(" ", strip=True)
        # Collapse whitespace
        text = re.sub(r"\s+", " ", text).strip()
        return text if text else None
    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def scrape_product(session: requests.Session, url: str) -> ProductData:
    """
    Scrape a single product detail page.

    Always returns a ProductData; missing fields are None rather than raising.
    """
    soup = fetch_page(session, url)
    if soup is None:
        # Return minimal stub so the caller can still log the URL
        return ProductData(
            name="[fetch failed]",
            brand=None,
            price_rsd=None,
            regular_price_rsd=None,
            description=None,
            ingredients=None,
            volume_size=None,
            product_url=url,
            image_url=None,
        )

    name = _extract_text(soup, config.DETAIL_NAME_SELECTORS) or "[unknown]"
    brand = _extract_brand(soup)
    price_rsd = _extract_price(soup, config.DETAIL_PRICE_SELECTORS)
    regular_price_rsd = _extract_price(soup, config.DETAIL_OLD_PRICE_SELECTORS)

    # If no sale price found, regular price becomes the main price
    if price_rsd is None and regular_price_rsd is not None:
        price_rsd = regular_price_rsd
        regular_price_rsd = None

    description = _extract_description(soup)
    ingredients = _find_ingredients(soup)
    volume_size = _find_volume(soup)
    image_url = _extract_image(soup)

    return ProductData(
        name=name,
        brand=brand,
        price_rsd=price_rsd,
        regular_price_rsd=regular_price_rsd,
        description=description,
        ingredients=ingredients,
        volume_size=volume_size,
        product_url=url,
        image_url=image_url,
    )
