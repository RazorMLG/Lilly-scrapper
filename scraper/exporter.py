"""
Exporter: write scraped products to CSV and/or Excel (.xlsx).
"""
from __future__ import annotations

import csv
import os
from datetime import datetime
from pathlib import Path
from typing import Sequence

from .product_scraper import ProductData

# Column order in output files
COLUMNS: list[str] = [
    "name",
    "brand",
    "price_rsd",
    "regular_price_rsd",
    "volume_size",
    "description",
    "ingredients",
    "product_url",
    "image_url",
]

# Human-readable header labels for Excel
COLUMN_LABELS: dict[str, str] = {
    "name":               "Product Name",
    "brand":              "Brand",
    "price_rsd":          "Price (RSD)",
    "regular_price_rsd":  "Regular Price (RSD)",
    "volume_size":        "Volume / Size",
    "description":        "Description",
    "ingredients":        "Ingredients",
    "product_url":        "Product URL",
    "image_url":          "Image URL",
}


def get_output_path(category_slug: str, extension: str, output_dir: str = "output") -> Path:
    """
    Build an output file path:  output/<slug>_<YYYYMMDD_HHMMSS>.<ext>
    Creates *output_dir* if it does not exist.
    """
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{category_slug}_{timestamp}.{extension}"
    return Path(output_dir) / filename


def export_csv(products: Sequence[ProductData], filepath: Path | str) -> None:
    """Write *products* to a CSV file at *filepath*."""
    filepath = Path(filepath)
    with filepath.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for p in products:
            row = p.to_dict()
            # Ensure all expected columns are present (fill missing with "")
            for col in COLUMNS:
                if row.get(col) is None:
                    row[col] = ""
            writer.writerow(row)


def export_xlsx(products: Sequence[ProductData], filepath: Path | str) -> None:
    """
    Write *products* to an Excel (.xlsx) file at *filepath*.

    Features:
    - Bold header row with human-readable labels
    - Auto-adjusted column widths (capped at 80 characters)
    - Frozen top row for easy scrolling
    """
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter
    except ImportError:
        raise RuntimeError(
            "openpyxl is required for Excel export. "
            "Install it with: pip install openpyxl"
        )

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Products"

    # Header row
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(fill_type="solid", fgColor="2D6A9F")
    header_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    headers = [COLUMN_LABELS.get(col, col) for col in COLUMNS]
    ws.append(headers)

    for col_idx, _ in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment

    ws.freeze_panes = "A2"
    ws.row_dimensions[1].height = 30

    # Data rows
    for product in products:
        row_data = product.to_dict()
        row = [row_data.get(col) or "" for col in COLUMNS]
        ws.append(row)

    # Auto-adjust column widths
    MAX_WIDTH = 80
    for col_idx, col_name in enumerate(COLUMNS, start=1):
        letter = get_column_letter(col_idx)
        header_len = len(COLUMN_LABELS.get(col_name, col_name))
        max_len = header_len
        for row in ws.iter_rows(min_row=2, min_col=col_idx, max_col=col_idx):
            for cell in row:
                if cell.value:
                    cell_len = len(str(cell.value).split("\n")[0])  # first line
                    max_len = max(max_len, cell_len)
        ws.column_dimensions[letter].width = min(max_len + 2, MAX_WIDTH)

    # Wrap text in long columns (description, ingredients)
    wrap_cols = {"description", "ingredients"}
    for col_idx, col_name in enumerate(COLUMNS, start=1):
        if col_name in wrap_cols:
            for row in ws.iter_rows(min_row=2, min_col=col_idx, max_col=col_idx):
                for cell in row:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")

    wb.save(str(filepath))
