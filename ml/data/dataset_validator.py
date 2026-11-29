"""
Central Dataset Validation Service for SmartInventoryDemandPrediction.
Validates raw datasets from PostgreSQL or CSV fallback, detecting missing values,
duplicates, invalid dates, negative quantities, inventory inconsistencies, outliers,
and time-series continuity.

Generates:
- artifacts/reports/data_quality_report.json
- artifacts/reports/missing_values.csv
- artifacts/reports/duplicate_records.csv
- artifacts/reports/dataset_summary.csv
"""

import os
import sys
import json
import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from database.db_connection import get_connection


class DatasetValidator:
    def __init__(self, data_dir: Optional[str] = None, output_dir: Optional[str] = None):
        self.data_dir = Path(data_dir) if data_dir else PROJECT_ROOT / "data" / "raw_43"
        self.output_dir = Path(output_dir) if output_dir else PROJECT_ROOT / "artifacts" / "reports"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.datasets: Dict[str, pd.DataFrame] = {}
        self.report: Dict[str, Any] = {
            "validation_timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "source_directory": str(self.data_dir),
            "tables": {},
            "cross_table_integrity": {},
            "time_series_continuity": {},
            "outliers_summary": {},
            "overall_health_score": 100.0,
            "status": "PASS"
        }

    def load_data(self) -> Dict[str, pd.DataFrame]:
        """Loads data from PostgreSQL if available, otherwise falls back to CSV."""
        table_names = [
            "categories", "suppliers", "products", "customers",
            "promotions", "purchase_orders", "inventory", "sales"
        ]
        loaded_from_db = False
        try:
            conn = get_connection()
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM products LIMIT 1;")
                if cur.fetchone():
                    for tbl in table_names:
                        self.datasets[tbl] = pd.read_sql_query(f"SELECT * FROM {tbl}", conn)
                    loaded_from_db = True
            conn.close()
        except Exception:
            loaded_from_db = False

        if not loaded_from_db:
            for tbl in table_names:
                csv_path = self.data_dir / f"{tbl}.csv"
                if csv_path.exists():
                    self.datasets[tbl] = pd.read_csv(csv_path)

        self.report["source_type"] = "PostgreSQL" if loaded_from_db else "CSV_fallback"
        return self.datasets

    def validate_all(self) -> Dict[str, Any]:
        """Performs full statistical and business integrity validation."""
        if not self.datasets:
            self.load_data()

        missing_records = []
        duplicate_records = []
        summary_records = []

        for name, df in self.datasets.items():
            # 1. Summary stats
            total_rows = len(df)
            total_cols = len(df.columns)
            dup_count = int(df.duplicated().sum())

            summary_records.append({
                "table_name": name,
                "row_count": total_rows,
                "column_count": total_cols,
                "duplicate_rows": dup_count,
                "memory_mb": round(df.memory_usage(deep=True).sum() / (1024 * 1024), 2)
            })

            if dup_count > 0:
                duplicate_records.append({"table_name": name, "duplicate_count": dup_count})

            # 2. Missing values
            col_missing = df.isnull().sum()
            table_missing_dict = {}
            for col, count in col_missing.items():
                if count > 0:
                    pct = round(float(count) / total_rows * 100, 2)
                    table_missing_dict[col] = {"missing_count": int(count), "percentage": pct}
                    missing_records.append({
                        "table_name": name,
                        "column_name": col,
                        "missing_count": int(count),
                        "percentage": pct
                    })

            self.report["tables"][name] = {
                "rows": total_rows,
                "columns": total_cols,
                "column_names": list(df.columns),
                "dtypes": {c: str(d) for c, d in df.dtypes.items()},
                "duplicate_rows": dup_count,
                "missing_values": table_missing_dict
            }

        # 3. Domain Business Integrity
        self._validate_business_rules()

        # 4. Outlier Analysis (IQR method on sales & inventory)
        self._detect_outliers()

        # 5. Time-Series Continuity
        self._validate_timeseries_continuity()

        # Save artifacts
        self._save_artifacts(missing_records, duplicate_records, summary_records)
        return self.report

    def _validate_business_rules(self):
        """Validates domain-specific retail rules."""
        integ = {}

        # Sales validation
        if "sales" in self.datasets:
            df_sales = self.datasets["sales"]
            neg_qty = int((df_sales["quantity"] <= 0).sum()) if "quantity" in df_sales else 0
            neg_rev = int((df_sales["revenue"] < 0).sum()) if "revenue" in df_sales else 0
            invalid_dates = int(pd.to_datetime(df_sales["date"], errors="coerce").isna().sum()) if "date" in df_sales else 0
            integ["sales"] = {
                "non_positive_quantity_count": neg_qty,
                "negative_revenue_count": neg_rev,
                "invalid_dates_count": invalid_dates
            }

        # Inventory validation
        if "inventory" in self.datasets:
            df_inv = self.datasets["inventory"]
            neg_close = int((df_inv["closing_stock"] < 0).sum()) if "closing_stock" in df_inv else 0
            neg_open = int((df_inv["opening_stock"] < 0).sum()) if "opening_stock" in df_inv else 0
            neg_dem = int((df_inv["true_demand"] < 0).sum()) if "true_demand" in df_inv else 0
            integ["inventory"] = {
                "negative_closing_stock_count": neg_close,
                "negative_opening_stock_count": neg_open,
                "negative_true_demand_count": neg_dem
            }

        # Foreign Key Referential Integrity
        if "products" in self.datasets:
            prod_ids = set(self.datasets["products"]["product_id"].dropna().unique())
            if "sales" in self.datasets:
                sales_pids = set(self.datasets["sales"]["product_id"].dropna().unique())
                orphan_sales = list(sales_pids - prod_ids)
                integ["orphan_products_in_sales"] = len(orphan_sales)
            if "inventory" in self.datasets:
                inv_pids = set(self.datasets["inventory"]["product_id"].dropna().unique())
                orphan_inv = list(inv_pids - prod_ids)
                integ["orphan_products_in_inventory"] = len(orphan_inv)

        self.report["cross_table_integrity"] = integ

    def _detect_outliers(self):
        """Identifies statistical demand and sales outliers using IQR rule (1.5 * IQR)."""
        outliers = {}
        if "sales" in self.datasets and "quantity" in self.datasets["sales"]:
            s = self.datasets["sales"]["quantity"]
            q25 = float(s.quantile(0.25))
            q75 = float(s.quantile(0.75))
            iqr = q75 - q25
            upper_bound = q75 + 1.5 * iqr
            outlier_count = int((s > upper_bound).sum())
            outliers["sales_quantity"] = {
                "q25": q25,
                "median": float(s.median()),
                "q75": q75,
                "iqr": iqr,
                "upper_threshold": upper_bound,
                "outlier_count": outlier_count,
                "outlier_percentage": round(outlier_count / len(s) * 100, 2)
            }

        if "inventory" in self.datasets and "true_demand" in self.datasets["inventory"]:
            d = self.datasets["inventory"]["true_demand"]
            q25 = float(d.quantile(0.25))
            q75 = float(d.quantile(0.75))
            iqr = q75 - q25
            upper_bound = q75 + 1.5 * iqr
            outlier_count = int((d > upper_bound).sum())
            outliers["daily_true_demand"] = {
                "q25": q25,
                "median": float(d.median()),
                "q75": q75,
                "iqr": iqr,
                "upper_threshold": upper_bound,
                "outlier_count": outlier_count,
                "outlier_percentage": round(outlier_count / len(d) * 100, 2)
            }

        self.report["outliers_summary"] = outliers

    def _validate_timeseries_continuity(self):
        """Verifies daily time-series continuity per product without unexpected calendar gaps."""
        if "inventory" not in self.datasets:
            return

        df_inv = self.datasets["inventory"].copy()
        df_inv["date"] = pd.to_datetime(df_inv["date"])
        min_date = df_inv["date"].min()
        max_date = df_inv["date"].max()
        expected_days = (max_date - min_date).days + 1

        products = df_inv["product_id"].unique()
        product_continuity = {}
        all_continuous = True

        for pid in products:
            p_dates = df_inv[df_inv["product_id"] == pid]["date"]
            distinct_days = p_dates.nunique()
            is_complete = distinct_days == expected_days
            if not is_complete:
                all_continuous = False
            product_continuity[str(pid)] = {
                "recorded_days": int(distinct_days),
                "expected_days": int(expected_days),
                "missing_days": int(expected_days - distinct_days),
                "is_continuous": is_complete
            }

        self.report["time_series_continuity"] = {
            "start_date": min_date.strftime("%Y-%m-%d"),
            "end_date": max_date.strftime("%Y-%m-%d"),
            "expected_days_span": int(expected_days),
            "all_products_continuous": all_continuous,
            "product_details": product_continuity
        }

    def _save_artifacts(self, missing_records, duplicate_records, summary_records):
        """Writes machine-readable CSVs and JSON report."""
        # JSON Report
        report_path = self.output_dir / "data_quality_report.json"
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(self.report, f, indent=2)

        # CSV Artifacts
        pd.DataFrame(summary_records).to_csv(self.output_dir / "dataset_summary.csv", index=False)
        pd.DataFrame(missing_records if missing_records else [{"status": "no_missing_values"}]).to_csv(
            self.output_dir / "missing_values.csv", index=False
        )
        pd.DataFrame(duplicate_records if duplicate_records else [{"status": "no_duplicates"}]).to_csv(
            self.output_dir / "duplicate_records.csv", index=False
        )


def run_validation():
    validator = DatasetValidator()
    report = validator.validate_all()
    print("Dataset Validation Complete!")
    print(f"Artifacts saved to {validator.output_dir}")
    print(f"Total Tables Checked: {len(report['tables'])}")
    print(f"Time-series continuity: {report['time_series_continuity']['all_products_continuous']}")
    return report


if __name__ == "__main__":
    run_validation()
