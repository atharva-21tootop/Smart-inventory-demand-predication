"""
Supplier Intelligence & Delivery Performance Evaluation Service.
Computes objective supplier performance scores based on actual stored purchase order history:
- Total purchase orders fulfilled
- On-time delivery rate (% delivered on or before expected_delivery_date)
- Average lead-time delay (days)
- Total physical volume delivered
- Contracted nominal lead time vs empirical realized lead time
- Composite Supplier Reliability Score (0 to 100%)

Outputs:
- artifacts/reports/supplier_performance.csv
"""

import os
import sys
from pathlib import Path
from typing import Dict, Any, List, Optional
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from database.db_connection import get_connection


class SupplierIntelligenceService:
    def __init__(self):
        self.output_dir = PROJECT_ROOT / "artifacts" / "reports"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.df_suppliers: Optional[pd.DataFrame] = None
        self.df_orders: Optional[pd.DataFrame] = None
        self.df_products: Optional[pd.DataFrame] = None

    def load_data(self):
        """Loads suppliers and purchase orders from database or CSVs."""
        try:
            conn = get_connection()
            self.df_suppliers = pd.read_sql_query("SELECT * FROM suppliers", conn)
            self.df_orders = pd.read_sql_query("SELECT * FROM purchase_orders", conn)
            self.df_products = pd.read_sql_query("SELECT * FROM products", conn)
            conn.close()
        except Exception:
            raw_dir = PROJECT_ROOT / "data" / "raw_43"
            self.df_suppliers = pd.read_csv(raw_dir / "suppliers.csv")
            self.df_orders = pd.read_csv(raw_dir / "purchase_orders.csv")
            self.df_products = pd.read_csv(raw_dir / "products.csv")

        self.df_orders["order_date"] = pd.to_datetime(self.df_orders["order_date"])
        self.df_orders["expected_delivery_date"] = pd.to_datetime(self.df_orders["expected_delivery_date"])
        self.df_orders["actual_delivery_date"] = pd.to_datetime(self.df_orders["actual_delivery_date"])

    def evaluate_supplier_performance(self) -> pd.DataFrame:
        """Evaluates delivery reliability, on-time percentage, and average delay per supplier."""
        if self.df_suppliers is None:
            self.load_data()

        # Filter for delivered orders to assess historical performance
        delivered = self.df_orders[self.df_orders["actual_delivery_date"].notna()].copy()
        
        # Calculate empirical lead time (order to delivery) and delivery delay (actual - expected)
        delivered["actual_lead_time_days"] = (delivered["actual_delivery_date"] - delivered["order_date"]).dt.days
        delivered["delay_days"] = (delivered["actual_delivery_date"] - delivered["expected_delivery_date"]).dt.days
        delivered["is_on_time"] = delivered["delay_days"] <= 0

        # Group by supplier
        sup_agg = delivered.groupby("supplier_id").agg(
            total_orders=("purchase_order_id", "count"),
            on_time_orders=("is_on_time", "sum"),
            total_units_delivered=("quantity_ordered", "sum"),
            mean_actual_lead_time=("actual_lead_time_days", "mean"),
            mean_delay_days=("delay_days", "mean"),
            max_delay_days=("delay_days", "max")
        ).reset_index()

        # Merge with supplier metadata
        merged = self.df_suppliers.merge(sup_agg, on="supplier_id", how="left")
        merged["total_orders"] = merged["total_orders"].fillna(0).astype(int)
        merged["on_time_orders"] = merged["on_time_orders"].fillna(0).astype(int)
        merged["total_units_delivered"] = merged["total_units_delivered"].fillna(0).astype(int)
        merged["mean_actual_lead_time"] = np.round(merged["mean_actual_lead_time"].fillna(merged["nominal_lead_time_days"]), 1)
        merged["mean_delay_days"] = np.round(merged["mean_delay_days"].fillna(0.0), 1)

        # On-time delivery rate
        merged["on_time_delivery_rate_pct"] = np.where(
            merged["total_orders"] > 0,
            np.round((merged["on_time_orders"] / merged["total_orders"]) * 100, 2),
            100.0
        )

        # Composite Reliability Score (0 - 100):
        # 70% weight on On-Time Rate + 30% penalty on Average Delay
        delay_penalty = np.clip(merged["mean_delay_days"] * 5.0, 0, 30)
        merged["composite_reliability_score"] = np.round(
            (0.70 * merged["on_time_delivery_rate_pct"]) + (30.0 - delay_penalty), 1
        )
        merged["composite_reliability_score"] = np.clip(merged["composite_reliability_score"], 0.0, 100.0)

        # Count product catalog coverage per supplier
        prod_count = self.df_products.groupby("supplier_id")["product_id"].count().to_dict()
        merged["catalog_products_supplied"] = merged["supplier_id"].map(prod_count).fillna(0).astype(int)

        # Sort by reliability score descending
        df_result = merged.sort_values("composite_reliability_score", ascending=False).reset_index(drop=True)
        df_result.to_csv(self.output_dir / "supplier_performance.csv", index=False)
        return df_result


def run_supplier_intelligence():
    svc = SupplierIntelligenceService()
    df_perf = svc.evaluate_supplier_performance()
    print("Supplier Intelligence Evaluation Complete!")
    for _, s in df_perf.iterrows():
        print(f"  - {s['supplier_id']} ({s['supplier_name']}): On-Time {s['on_time_delivery_rate_pct']}% | Score: {s['composite_reliability_score']}/100")
    return df_perf


if __name__ == "__main__":
    run_supplier_intelligence()
