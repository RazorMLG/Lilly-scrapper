#!/usr/bin/env python3
"""
Lilly.rs product scraper — CLI entry point.

Usage examples:
    python main.py --category moisturizer
    python main.py --category shampoo --xlsx
    python main.py --url "https://www.lilly.rs/nega-lica/hidratantne-kreme"
    python main.py --list-categories
"""
from __future__ import annotations

import argparse
import re
import sys
import time
import random
from pathlib import Path
from urllib.parse import urljoin

from scraper import config
from scraper.category_scraper import scrape_category
from scraper.product_scraper import scrape_product
from scraper.exporter import export_csv, export_xlsx, get_output_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Scrape product data from lilly.rs and export to CSV/Excel.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --category moisturizer
  python main.py --category shampoo --xlsx
  python main.py --url "https://www.lilly.rs/nega-lica/hidratantne-kreme"
  python main.py --url "https://www.lilly.rs/nega-kose/samponi" --xlsx
  python main.py --list-categories
        """,
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--category",
        metavar="NAME",
        help="Friendly category name (see --list-categories for available names).",
    )
    source.add_argument(
        "--url",
        metavar="URL",
        help="Direct URL of any lilly.rs category listing page.",
    )
    source.add_argument(
        "--list-categories",
        action="store_true",
        help="Print all available category name → URL mappings and exit.",
    )
    parser.add_argument(
        "--xlsx",
        action="store_true",
        help="Also export an Excel (.xlsx) file in addition to CSV.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=None,
        metavar="SECONDS",
        help=f"Minimum delay between requests in seconds "
             f"(default: {config.REQUEST_DELAY[0]}).",
    )
    parser.add_argument(
        "--output-dir",
        default=config.OUTPUT_DIR,
        metavar="DIR",
        help=f"Directory to write output files (default: '{config.OUTPUT_DIR}').",
    )
    return parser


def list_categories() -> None:
    print("Available category names:\n")
    max_len = max(len(k) for k in config.CATEGORY_MAP)
    for name, path in sorted(config.CATEGORY_MAP.items()):
        url = urljoin(config.BASE_URL, path)
        print(f"  {name:<{max_len}}  →  {url}")
    print()


def category_slug_from_url(url: str) -> str:
    """Derive a safe filesystem slug from a URL path."""
    path = url.rstrip("/").split("/")[-1]
    slug = re.sub(r"[^\w-]", "-", path).strip("-")
    return slug or "category"


def run(args: argparse.Namespace) -> int:
    """Main scraping workflow. Returns an exit code (0 = success)."""

    # ---- Override delay if requested ----
    if args.delay is not None:
        if args.delay < 0:
            print("[error] --delay must be a non-negative number.")
            return 1
        # Adjust both bounds; keep a 0.5s spread
        config.REQUEST_DELAY = (args.delay, max(args.delay + 0.5, args.delay * 1.5))

    # ---- Resolve category URL ----
    if args.category:
        cat_name = args.category.lower().strip()
        if cat_name not in config.CATEGORY_MAP:
            print(f"[error] Unknown category '{cat_name}'.")
            print("Run with --list-categories to see available names.")
            return 1
        category_url = urljoin(config.BASE_URL, config.CATEGORY_MAP[cat_name])
        slug = cat_name
    elif args.url:
        category_url = args.url
        slug = category_slug_from_url(args.url)
    else:
        print("[error] Provide --category, --url, or --list-categories.")
        return 1

    print(f"Starting scraper for: {category_url}")
    print(f"Output directory    : {args.output_dir}")
    print()

    # ---- Create HTTP session ----
    session = config.make_session()

    # ---- Step 1: collect all product URLs ----
    product_urls = scrape_category(session, category_url, verbose=True)

    if not product_urls:
        print("\n[warn] No product URLs found. The category may be empty or blocked.")
        return 1

    total = len(product_urls)
    print(f"\nScraping {total} product detail pages...\n")

    # ---- Step 2: scrape each product detail page ----
    products = []
    failed = 0

    for idx, url in enumerate(product_urls, start=1):
        print(f"  Product {idx}/{total}: {url}")
        try:
            product = scrape_product(session, url)
            products.append(product)
            if product.name == "[fetch failed]":
                failed += 1
                print(f"    -> [failed to fetch]")
            else:
                price_str = product.price_rsd or "N/A"
                print(f"    -> {product.name!r} | {product.brand or 'N/A'} | {price_str}")
        except Exception as exc:
            print(f"    -> [error] {exc}")
            failed += 1

        # Polite delay between product requests
        if idx < total:
            delay = random.uniform(*config.REQUEST_DELAY)
            time.sleep(delay)

    print(f"\nFinished scraping. {len(products)} products collected "
          f"({failed} failed).")

    if not products:
        print("[error] No products scraped successfully.")
        return 1

    # ---- Step 3: export ----
    csv_path = get_output_path(slug, "csv", args.output_dir)
    export_csv(products, csv_path)
    print(f"\nCSV saved  : {csv_path}")

    if args.xlsx:
        xlsx_path = get_output_path(slug, "xlsx", args.output_dir)
        export_xlsx(products, xlsx_path)
        print(f"Excel saved: {xlsx_path}")

    print(f"\nDone. {len(products)} products exported to {args.output_dir}/")
    return 0


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.list_categories:
        list_categories()
        sys.exit(0)

    if not args.category and not args.url:
        parser.print_help()
        sys.exit(1)

    sys.exit(run(args))


if __name__ == "__main__":
    main()
