"""Load the bundled synthetic CSV dataset into the application's SQL shape.

The data is read-only and is used by dashboards and offline ML development when
PostgreSQL is unavailable. PostgreSQL remains the source of truth when connected.
"""

from functools import lru_cache
import os
from pathlib import Path
from typing import Dict

import pandas as pd
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


def _dataset_dir() -> Path:
    configured = os.getenv("DATA_DIR")
    candidates = [Path(configured)] if configured else []
    candidates.extend([
        PROJECT_ROOT / "data" / "raw",
        PROJECT_ROOT / "data" / "raw_43",
        PROJECT_ROOT / "data" / "demo_generated",
        PROJECT_ROOT / "data" / "raw_42",
    ])
    for path in candidates:
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        if all((path / f"{name}.csv").is_file() for name in (
            "categories", "suppliers", "products", "customers", "promotions",
            "purchase_orders", "inventory", "sales",
        )):
            return path
    raise FileNotFoundError(
        "No complete synthetic dataset was found. Set DATA_DIR in .env or restore "
        "the data/raw_43 CSV files."
    )


@lru_cache(maxsize=1)
def load_local_tables() -> Dict[str, pd.DataFrame]:
    """Return normalized copies of the bundled CSV tables, cached per process."""
    source = _dataset_dir()
    tables = {name: pd.read_csv(source / f"{name}.csv") for name in (
        "categories", "suppliers", "products", "customers", "promotions",
        "purchase_orders", "inventory", "sales",
    )}

    categories = tables["categories"].copy()
    if "category_id" not in categories:
        categories.insert(0, "category_id", range(1, len(categories) + 1))
    tables["categories"] = categories

    suppliers = tables["suppliers"].rename(columns={
        "id": "supplier_id", "name": "supplier_name",
    })
    tables["suppliers"] = suppliers

    products = tables["products"].rename(columns={
        "id": "product_id", "name": "product_name",
    })
    category_ids = dict(zip(categories["category_name"], categories["category_id"]))
    if "category_id" not in products:
        products["category_id"] = products["category"].map(category_ids)
    products = products.drop(columns=["category"], errors="ignore")
    if "stock_unit" not in products:
        products["stock_unit"] = "Units"
    tables["products"] = products

    # SQLite/pandas use numeric booleans; normalize string CSV flags first.
    inventory = tables["inventory"].copy()
    inventory["stockout_flag"] = inventory["stockout_flag"].map(
        lambda value: str(value).strip().lower() in {"true", "1", "yes"}
    )
    tables["inventory"] = inventory
    return tables


def dataset_path() -> Path:
    """Expose the selected dataset directory for status messages."""
    return _dataset_dir()
