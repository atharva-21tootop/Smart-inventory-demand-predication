"""
Interactive What-If Inventory Simulation Engine.
Simulates daily inventory trajectories over forward planning horizons under configurable scenarios:
1. Baseline Scenario (100% Demand, Standard Lead Time, 95% Service Level)
2. Demand Surge Scenario (+25% Demand Surge, Standard Lead Time, 95% Service Level)
3. Supply Chain Disruption Scenario (100% Demand, +50% Lead Time Delay, 95% Service Level)
4. High-Reliability Buffering (100% Demand, Standard Lead Time, 99% Service Level)
5. Lean Just-In-Time Buffering (100% Demand, Standard Lead Time, 85% Service Level)

Outputs:
- artifacts/reports/simulation_summary.json
- artifacts/plots/inventory_simulation_tradeoff.png
- artifacts/plots/safety_stock_vs_service_level.png
"""

import os
import sys
import json
import tempfile
from pathlib import Path
from typing import Dict, Any, List, Optional
import numpy as np
import pandas as pd
from scipy import stats

os.environ["MPLCONFIGDIR"] = os.path.join(tempfile.gettempdir(), "matplotlib_cache")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.inventory_decision.replenishment_service import ReplenishmentService


class InventorySimulationEngine:
    def __init__(self, output_dir: Optional[str] = None):
        self.output_dir = Path(output_dir) if output_dir else PROJECT_ROOT / "artifacts" / "reports"
        self.plots_dir = PROJECT_ROOT / "artifacts" / "plots"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.plots_dir.mkdir(parents=True, exist_ok=True)

        self.replenishment_svc = ReplenishmentService()
        self.base_recs = self.replenishment_svc.calculate_replenishment_recommendations()

    def simulate_scenario(
        self,
        scenario_name: str,
        demand_multiplier: float = 1.0,
        lead_time_multiplier: float = 1.0,
        service_level: float = 0.95,
        horizon_days: int = 30
    ) -> Dict[str, Any]:
        """Simulates 30-day inventory dynamics across all catalog products."""
        z = float(stats.norm.ppf(service_level))
        daily_holding_rate = 0.20 / 365.0  # 20% annual holding cost rate

        total_stockout_events = 0
        total_lost_units = 0
        total_holding_cost = 0.0
        total_procurement_cost = 0.0
        total_demand_simulated = 0.0
        total_demand_satisfied = 0.0

        for _, row in self.base_recs.iterrows():
            cost = row["cost_price"]
            d_mean = row["daily_forecast_demand"] * demand_multiplier
            d_std = row["demand_std_dev"] * np.sqrt(demand_multiplier)
            lt = max(1, int(np.ceil(row["nominal_lead_time_days"] * lead_time_multiplier)))

            # Dynamic safety stock and reorder point under scenario
            ss = int(np.ceil(z * d_std * np.sqrt(lt)))
            rop = int(np.ceil(d_mean * lt)) + ss
            moq = 50

            current_stock = float(row["on_hand_stock"])
            pipeline_orders = []  # List of (arrival_day, qty)

            for day in range(1, horizon_days + 1):
                # 1. Receive delivered purchase orders
                delivered_today = sum(qty for arr_day, qty in pipeline_orders if arr_day == day)
                current_stock += delivered_today
                pipeline_orders = [(arr_day, qty) for arr_day, qty in pipeline_orders if arr_day > day]

                # 2. Daily stochastic demand realization
                demand_today = max(0.0, np.random.normal(d_mean, d_std))
                total_demand_simulated += demand_today

                # 3. Fulfill demand
                if current_stock >= demand_today:
                    current_stock -= demand_today
                    total_demand_satisfied += demand_today
                else:
                    total_demand_satisfied += current_stock
                    lost = demand_today - current_stock
                    total_lost_units += lost
                    total_stockout_events += 1
                    current_stock = 0.0

                # 4. Holding cost on ending stock
                total_holding_cost += current_stock * cost * daily_holding_rate

                # 5. Check reorder point
                incoming = sum(qty for _, qty in pipeline_orders)
                inv_pos = current_stock + incoming
                if inv_pos <= rop:
                    order_qty = max(moq, rop - inv_pos + 50)
                    arrival = day + lt
                    pipeline_orders.append((arrival, order_qty))
                    total_procurement_cost += order_qty * cost

        fill_rate = round(float(total_demand_satisfied / (total_demand_simulated + 1e-6)) * 100, 2)
        return {
            "scenario_name": scenario_name,
            "demand_multiplier": demand_multiplier,
            "lead_time_multiplier": lead_time_multiplier,
            "target_service_level": f"{int(service_level * 100)}%",
            "achieved_fill_rate_pct": fill_rate,
            "total_stockout_events": int(total_stockout_events),
            "total_lost_sales_units": int(np.ceil(total_lost_units)),
            "total_holding_cost_inr": round(float(total_holding_cost), 2),
            "total_procurement_cost_inr": round(float(total_procurement_cost), 2)
        }

    def run_all_scenarios(self) -> Dict[str, Any]:
        """Runs the 5 core strategic management scenarios and generates trade-off visualizations."""
        np.random.seed(42)  # Fixed reproducible seed for Monte-Carlo trajectory simulation

        scenarios = [
            ("Baseline_95SL", 1.0, 1.0, 0.95),
            ("Demand_Surge_+25%", 1.25, 1.0, 0.95),
            ("Supply_Delay_+50%", 1.0, 1.5, 0.95),
            ("High_Reliability_99SL", 1.0, 1.0, 0.99),
            ("Lean_JIT_85SL", 1.0, 1.0, 0.85)
        ]

        results = []
        for name, d_mult, lt_mult, sl in scenarios:
            res = self.simulate_scenario(name, d_mult, lt_mult, sl)
            results.append(res)

        summary = {
            "simulation_horizon_days": 30,
            "catalog_products_count": len(self.base_recs),
            "scenarios_evaluated": results
        }

        # Save summary JSON
        with open(self.output_dir / "simulation_summary.json", "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)

        # Plot 1: Simulation Tradeoff Plot (Stockout vs Holding Cost)
        self._plot_simulation_tradeoffs(results)

        # Plot 2: Safety Stock vs Service Level Curve
        self._plot_safety_stock_curve()

        return summary

    def _plot_simulation_tradeoffs(self, results: List[Dict[str, Any]]):
        """Generates trade-off visualization between stockout events and holding costs."""
        df_res = pd.DataFrame(results)

        fig, ax1 = plt.subplots(figsize=(10, 5))
        color = "#1f77b4"
        ax1.set_xlabel("Simulation Scenario", fontsize=11, fontweight="bold")
        ax1.set_ylabel("Stockout Events (30-Day Period)", color=color, fontsize=11, fontweight="bold")
        bars = ax1.bar(df_res["scenario_name"], df_res["total_stockout_events"], color=color, alpha=0.7, width=0.45)
        ax1.tick_params(axis="y", labelcolor=color)
        plt.xticks(rotation=15)

        # Overlay Holding Cost on secondary axis
        ax2 = ax1.twinx()
        color2 = "#d62728"
        ax2.set_ylabel("Total Holding Cost (₹)", color=color2, fontsize=11, fontweight="bold")
        ax2.plot(df_res["scenario_name"], df_res["total_holding_cost_inr"], color=color2, marker="o", lw=2.5, markersize=8)
        ax2.tick_params(axis="y", labelcolor=color2)

        fig.suptitle("Inventory Strategy Tradeoff: Stockout Events vs Holding Capital Across Scenarios", fontsize=12, fontweight="bold")
        plt.tight_layout()
        plt.savefig(self.plots_dir / "inventory_simulation_tradeoff.png", dpi=300)
        plt.close(fig)

    def _plot_safety_stock_curve(self):
        """Generates safety stock buffer curve across increasing service levels (80% to 99.9%)."""
        service_levels = np.linspace(0.80, 0.999, 100)
        avg_d_std = float(self.base_recs["demand_std_dev"].mean())
        avg_lt = float(self.base_recs["nominal_lead_time_days"].mean())

        safety_stocks = [stats.norm.ppf(sl) * avg_d_std * np.sqrt(avg_lt) for sl in service_levels]

        fig, ax = plt.subplots(figsize=(9, 5))
        ax.plot(service_levels * 100, safety_stocks, color="#2ca02c", lw=2.5, label="Required Safety Stock Buffer")
        
        # Mark key operational points
        for sl in [0.90, 0.95, 0.99]:
            ss_val = stats.norm.ppf(sl) * avg_d_std * np.sqrt(avg_lt)
            ax.scatter([sl * 100], [ss_val], color="red", s=60, zorder=5)
            ax.annotate(f"{sl*100:.0f}% SL\n({ss_val:.1f} u)", (sl * 100, ss_val), xytext=(-25, 10), textcoords="offset points", fontsize=8)

        ax.set_title("Safety Stock Buffer Non-Linearity vs Cycle Service Level", fontsize=13, fontweight="bold", pad=12)
        ax.set_xlabel("Target Cycle Service Level (%)", fontsize=11)
        ax.set_ylabel("Safety Stock Buffer Units (Catalog Average)", fontsize=11)
        ax.grid(True, linestyle="--", alpha=0.5)
        ax.legend()
        plt.tight_layout()
        plt.savefig(self.plots_dir / "safety_stock_vs_service_level.png", dpi=300)
        plt.close(fig)


def run_simulation():
    engine = InventorySimulationEngine()
    summary = engine.run_all_scenarios()
    print("What-If Inventory Simulation Complete!")
    for s in summary["scenarios_evaluated"]:
        print(f"  - {s['scenario_name']}: Fill Rate {s['achieved_fill_rate_pct']}% | Stockouts: {s['total_stockout_events']} | Holding Cost: ₹{s['total_holding_cost_inr']:,.2f}")
    return summary


if __name__ == "__main__":
    run_simulation()
