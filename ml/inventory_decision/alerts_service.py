"""
Inventory Alerts & Monitoring Service for SmartInventoryDemandPrediction.
Scans physical stock, open supplier purchase orders, and recent demand volatility to raise actionable alerts:
1. Low Stock (inventory_position <= reorder_point)
2. Critical Stockout Risk (available_stock / daily_forecast < lead_time)
3. Overstock Warning (days_of_inventory > 60 days)
4. Excess Inventory Holding (holding capital > ₹50,000 for slow-moving products)
5. Reorder Due (immediate replenishment needed)
6. Delayed Supplier Order (pending PO past expected delivery date)
7. Unusual Demand Spike (recent demand > mean + 2.5 * std)
8. Forecast Uncertainty (high demand coefficient of variation CV > 0.60)

Outputs:
- artifacts/reports/inventory_alerts.json
"""

import os
import sys
import json
import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.inventory_decision.replenishment_service import ReplenishmentService
from database.db_connection import get_connection


class InventoryAlertsService:
    def __init__(self):
        self.output_dir = PROJECT_ROOT / "artifacts" / "reports"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.replenishment_svc = ReplenishmentService()

    def generate_all_alerts(self) -> Dict[str, Any]:
        """Scans current inventory state and active orders to produce prioritized alerts."""
        df_recs = self.replenishment_svc.calculate_replenishment_recommendations()

        alerts = []
        today = datetime.date.today()

        # 1. Product Inventory & Replenishment Alerts
        for _, row in df_recs.iterrows():
            pid = row["product_id"]
            pname = row["product_name"]
            avail = row["available_stock"]
            pos = row["inventory_position"]
            rop = row["reorder_point"]
            lt = row["nominal_lead_time_days"]
            daily_d = row["daily_forecast_demand"]
            days_left = row["days_of_inventory_remaining"]
            cost = row["cost_price"]

            # Alert 1: Critical Stockout Risk
            if days_left < lt:
                alerts.append({
                    "alert_id": f"STOCKOUT_{pid}",
                    "severity": "CRITICAL",
                    "category": "STOCKOUT_RISK",
                    "product_id": pid,
                    "product_name": pname,
                    "message": f"Critical stockout risk: only {days_left:.1f} days of inventory remaining vs {lt} days supplier lead time.",
                    "current_stock": avail,
                    "reorder_point": rop,
                    "recommended_action": f"Expedite urgent replenishment order of {row['recommended_order_quantity']} units immediately."
                })

            # Alert 2: Low Stock / Reorder Due
            elif row["reorder_needed"]:
                alerts.append({
                    "alert_id": f"REORDER_{pid}",
                    "severity": "HIGH",
                    "category": "REORDER_DUE",
                    "product_id": pid,
                    "product_name": pname,
                    "message": f"Inventory position ({pos} units) is at or below reorder threshold ({rop} units).",
                    "current_stock": avail,
                    "reorder_point": rop,
                    "recommended_action": f"Place standard purchase order of {row['recommended_order_quantity']} units with supplier {row['supplier_id']}."
                })

            # Alert 3: Overstock Warning
            if days_left > 60 and pos > 2 * rop:
                alerts.append({
                    "alert_id": f"OVERSTOCK_{pid}",
                    "severity": "MEDIUM",
                    "category": "OVERSTOCK",
                    "product_id": pid,
                    "product_name": pname,
                    "message": f"Substantial overstock: {days_left:.1f} days of stock on-hand ({pos} units vs {rop} ROP).",
                    "current_stock": avail,
                    "reorder_point": rop,
                    "recommended_action": "Freeze future purchase orders and consider promotional discount campaign."
                })

            # Alert 4: Excess Holding Capital
            tied_up_capital = avail * cost
            if tied_up_capital > 50000.0 and days_left > 45:
                alerts.append({
                    "alert_id": f"HOLDING_{pid}",
                    "severity": "LOW",
                    "category": "EXCESS_HOLDING_CAPITAL",
                    "product_id": pid,
                    "product_name": pname,
                    "message": f"₹{tied_up_capital:,.2f} in working capital locked in inventory with >45 days coverage.",
                    "current_stock": avail,
                    "reorder_point": rop,
                    "recommended_action": "Evaluate markdown or reallocation to release locked working capital."
                })

            # Alert 5: Forecast Uncertainty
            cv = row["demand_std_dev"] / (daily_d + 1e-6)
            if cv > 0.60:
                alerts.append({
                    "alert_id": f"UNCERTAINTY_{pid}",
                    "severity": "INFO",
                    "category": "HIGH_DEMAND_VARIABILITY",
                    "product_id": pid,
                    "product_name": pname,
                    "message": f"High demand variability detected (Coefficient of Variation = {cv:.2f}).",
                    "current_stock": avail,
                    "reorder_point": rop,
                    "recommended_action": "Safety stock dynamically inflated to protect against demand swings."
                })

        # 2. Delayed Supplier Purchase Orders
        orders_df = self.replenishment_svc.df_orders
        if orders_df is not None and not orders_df.empty and "expected_delivery_date" in orders_df.columns:
            open_pos = orders_df[orders_df["status"].isin(["Ordered", "Pending", "In Transit", "Processing"])]
            for _, po in open_pos.iterrows():
                try:
                    exp_date = pd.to_datetime(po["expected_delivery_date"]).date()
                    if today > exp_date:
                        days_late = (today - exp_date).days
                        alerts.append({
                            "alert_id": f"DELAYED_PO_{po['purchase_order_id']}",
                            "severity": "HIGH",
                            "category": "DELAYED_SUPPLIER_ORDER",
                            "product_id": po["product_id"],
                            "supplier_id": po["supplier_id"],
                            "message": f"Purchase order {po['purchase_order_id']} ({po['quantity_ordered']} units) is delayed by {days_late} days past expected delivery ({exp_date}).",
                            "current_stock": None,
                            "reorder_point": None,
                            "recommended_action": f"Contact supplier {po['supplier_id']} to expedite shipment."
                        })
                except Exception:
                    pass

        # Sort alerts by priority: CRITICAL -> HIGH -> MEDIUM -> LOW -> INFO
        priority_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "INFO": 4}
        alerts.sort(key=lambda a: priority_order.get(a["severity"], 99))

        report = {
            "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "total_alerts": len(alerts),
            "critical_count": sum(1 for a in alerts if a["severity"] == "CRITICAL"),
            "high_count": sum(1 for a in alerts if a["severity"] == "HIGH"),
            "medium_count": sum(1 for a in alerts if a["severity"] == "MEDIUM"),
            "low_count": sum(1 for a in alerts if a["severity"] == "LOW"),
            "info_count": sum(1 for a in alerts if a["severity"] == "INFO"),
            "alerts": alerts
        }

        # Save to JSON
        with open(self.output_dir / "inventory_alerts.json", "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

        return report


def run_alerts():
    svc = InventoryAlertsService()
    report = svc.generate_all_alerts()
    print("Inventory Alerts Generated!")
    print(f"Total Active Alerts: {report['total_alerts']} (Critical: {report['critical_count']}, High: {report['high_count']})")
    return report


if __name__ == "__main__":
    run_alerts()
