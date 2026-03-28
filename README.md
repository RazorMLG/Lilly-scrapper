# Lilly.rs Product Scraper

A Python web scraper for [lilly.rs](https://www.lilly.rs), a Serbian cosmetics and pharmacy e-shop. Scrapes all products from a given category and exports results to CSV and/or Excel.

## Requirements

- Python 3.10+
- pip packages: `requests`, `beautifulsoup4`, `lxml`, `openpyxl`

## Installation

```bash
pip install -r requirements.txt
```

## Usage

### Scrape a named category to CSV

```bash
python main.py --category moisturizer
```

### Scrape a named category and also export Excel

```bash
python main.py --category shampoo --xlsx
```

### Scrape an arbitrary category URL

```bash
python main.py --url "https://www.lilly.rs/nega-lica/hidratantne-kreme"
python main.py --url "https://www.lilly.rs/nega-kose/samponi" --xlsx
```

### List all available category names

```bash
python main.py --list-categories
```

### Override the request delay (seconds between requests)

```bash
python main.py --category serum --delay 2.0
```

### Write output to a custom directory

```bash
python main.py --category cleanser --output-dir /tmp/lilly-data
```

## Available Categories

| Name | URL |
|------|-----|
| moisturizer | /nega-lica/hidratantne-kreme |
| shampoo | /nega-kose/samponi |
| cleanser | /nega-lica/cistaci-za-lice |
| serum | /nega-lica/serumi |
| sunscreen | /nega-lica/zastita-od-sunca |
| conditioner | /nega-kose/regeneratori |
| foundation | /sminkanje/puder |
| lipstick | /sminkanje/ruzevi-za-usne |
| eye-cream | /nega-lica/kreme-za-oci |
| body-lotion | /nega-tela/losioni-za-telo |
| face-mask | /nega-lica/maske-za-lice |
| toner | /nega-lica/toneri |
| eye-makeup | /sminkanje/oci |
| perfume | /parfemi |
| deodorant | /dezodoransi |

Use `python main.py --list-categories` for the full list with exact URLs.

## Output

Files are written to the `output/` directory with the naming pattern:

```
output/<category>_<YYYYMMDD_HHMMSS>.csv
output/<category>_<YYYYMMDD_HHMMSS>.xlsx   # with --xlsx flag
```

### Output Columns

| Column | Description |
|--------|-------------|
| name | Product name |
| brand | Brand / manufacturer |
| price_rsd | Final / sale price in RSD |
| regular_price_rsd | Original price when on sale |
| volume_size | Volume or size (e.g. 250 ml) |
| description | Product description |
| ingredients | Full INCI ingredients list |
| product_url | Link to the product page |
| image_url | Link to the main product image |

## Project Structure

```
Lilly-scrapper/
├── scraper/
│   ├── __init__.py
│   ├── config.py            # URLs, headers, category map, CSS selectors
│   ├── category_scraper.py  # Pagination + product URL collection
│   ├── product_scraper.py   # Product detail extraction
│   └── exporter.py          # CSV and Excel export
├── output/                  # Scraped data (gitignored)
├── main.py                  # CLI entry point
├── requirements.txt
└── README.md
```

## Rate Limiting

The scraper uses polite request delays (1–2 seconds by default) between all requests. Use `--delay` to increase the delay on slower connections or to be more polite to the server.

## Notes

- The site runs on Magento 2 with the Hyvä theme and uses Cloudflare CDN. Scraping from residential IP addresses is more reliable than data-center IPs.
- Missing product fields (brand, ingredients, volume, etc.) are left empty in the output rather than causing errors.
- Failed product fetches are logged and counted; a summary is printed at the end of each run.
- The scraper uses multiple CSS selector fallbacks to handle potential theme variations.
