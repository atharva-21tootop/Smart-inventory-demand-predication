"""
Exploratory Data Analysis (EDA) Engine for SmartInventoryDemandPrediction.
Calculates statistical distributions (mean, median, mode, variance, std, IQR, skewness, kurtosis),
correlation analysis, category-level performance, and generates 6 high-resolution publication-quality plots:
1. Demand distribution histogram with KDE.
2. Category-wise boxplot.
3. Correlation heatmap.
4. Daily/weekly demand time-series plot.
5. Category-wise demand and revenue comparison.
6. Price versus demand scatterplot.

Artifacts saved to: artifacts/plots/ and artifacts/reports/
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

# Configure headless matplotlib environment
os.environ["MPLCONFIGDIR"] = os.path.join(tempfile.gettempdir(), "matplotlib_cache")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from database.db_connection import get_connection


class EDAEngine:
    def __init__(self, plots_dir: Optional[str] = None, reports_dir: Optional[str] = None):
        self.plots_dir = Path(plots_dir) if plots_dir else PROJECT_ROOT / "artifacts" / "plots"
        self.reports_dir = Path(reports_dir) if reports_dir else PROJECT_ROOT / "artifacts" / "reports"
        self.plots_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)

        self.df_sales: Optional[pd.DataFrame] = None
        self.df_inv: Optional[pd.DataFrame] = None
        self.df_prod: Optional[pd.DataFrame] = None
        self.df_cat: Optional[pd.DataFrame] = None

    def load_data(self):
        """Loads data from PostgreSQL if running, otherwise from raw CSVs."""
        try:
            conn = get_connection()
            self.df_sales = pd.read_sql_query("SELECT * FROM sales", conn)
            self.df_inv = pd.read_sql_query("SELECT * FROM inventory", conn)
            self.df_prod = pd.read_sql_query("SELECT * FROM products", conn)
            self.df_cat = pd.read_sql_query("SELECT * FROM categories", conn)
            conn.close()
        except Exception:
            raw_dir = PROJECT_ROOT / "data" / "raw_43"
            self.df_sales = pd.read_csv(raw_dir / "sales.csv")
            self.df_inv = pd.read_csv(raw_dir / "inventory.csv")
            self.df_prod = pd.read_csv(raw_dir / "products.csv")
            self.df_cat = pd.read_csv(raw_dir / "categories.csv")

        self.df_sales["date"] = pd.to_datetime(self.df_sales["date"])
        self.df_inv["date"] = pd.to_datetime(self.df_inv["date"])

    def compute_statistical_summary(self) -> Dict[str, Any]:
        """Computes comprehensive univariate and bivariate descriptive statistics."""
        if self.df_inv is None:
            self.load_data()

        demand_series = self.df_inv["true_demand"].astype(float)
        sales_qty_series = self.df_sales["quantity"].astype(float)

        def get_stats(s: pd.Series) -> Dict[str, float]:
            mode_val = float(s.mode().iloc[0]) if not s.mode().empty else float(s.median())
            q25 = float(s.quantile(0.25))
            q75 = float(s.quantile(0.75))
            return {
                "count": int(len(s)),
                "mean": round(float(s.mean()), 4),
                "median": round(float(s.median()), 4),
                "mode": round(mode_val, 4),
                "variance": round(float(s.var()), 4),
                "std": round(float(s.std()), 4),
                "min": round(float(s.min()), 4),
                "q25": round(q25, 4),
                "q75": round(q75, 4),
                "iqr": round(q75 - q25, 4),
                "max": round(float(s.max()), 4),
                "skewness": round(float(stats.skew(s)), 4),
                "kurtosis": round(float(stats.kurtosis(s)), 4)
            }

        stats_summary = {
            "daily_true_demand": get_stats(demand_series),
            "sales_transaction_quantity": get_stats(sales_qty_series)
        }

        # Save summary
        with open(self.reports_dir / "eda_statistical_summary.json", "w", encoding="utf-8") as f:
            json.dump(stats_summary, f, indent=2)

        return stats_summary

    def generate_all_plots(self) -> List[str]:
        """Generates all 6 required statistical visualizations and saves to artifacts/plots/."""
        if self.df_inv is None:
            self.load_data()

        saved_plots = []
        plt.style.use("seaborn-v0_8-whitegrid" if "seaborn-v0_8-whitegrid" in plt.style.available else "default")

        # -------------------------------------------------------------
        # Plot 1: Demand distribution histogram with KDE
        # -------------------------------------------------------------
        p1 = self.plots_dir / "1_demand_distribution_histogram.png"
        fig, ax = plt.subplots(figsize=(9, 5))
        demand = self.df_inv["true_demand"]
        ax.hist(demand, bins=30, density=True, color="#1f77b4", alpha=0.65, edgecolor="white", label="Empirical Density")
        
        # Fit Gaussian KDE
        kde = stats.gaussian_kde(demand)
        x_grid = np.linspace(demand.min(), demand.max(), 200)
        ax.plot(x_grid, kde(x_grid), color="#d62728", lw=2.5, label="Gaussian KDE")
        
        ax.axvline(demand.mean(), color="#2ca02c", linestyle="--", lw=2, label=f"Mean: {demand.mean():.1f}")
        ax.axvline(demand.median(), color="#ff7f0e", linestyle=":", lw=2, label=f"Median: {demand.median():.1f}")
        ax.set_title("1. Daily Product Demand Distribution (True Demand)", fontsize=13, fontweight="bold", pad=12)
        ax.set_xlabel("Daily Demand Units", fontsize=11)
        ax.set_ylabel("Probability Density", fontsize=11)
        ax.legend(frameon=True)
        plt.tight_layout()
        plt.savefig(p1, dpi=300)
        plt.close(fig)
        saved_plots.append(str(p1))

        # -------------------------------------------------------------
        # Plot 2: Category-wise boxplot
        # -------------------------------------------------------------
        p2 = self.plots_dir / "2_category_wise_boxplot.png"
        fig, ax = plt.subplots(figsize=(10, 5.5))
        # Merge product category info
        inv_merged = self.df_inv.merge(self.df_prod[["product_id", "category_id"]], on="product_id", how="left")
        if self.df_cat is not None and "category_name" in self.df_cat.columns:
            inv_merged = inv_merged.merge(self.df_cat[["category_id", "category_name"]], on="category_id", how="left")
            cat_col = "category_name"
        else:
            cat_col = "category_id"

        categories = sorted(inv_merged[cat_col].dropna().unique())
        box_data = [inv_merged[inv_merged[cat_col] == c]["true_demand"].dropna() for c in categories]
        
        box = ax.boxplot(box_data, tick_labels=[str(c) for c in categories], patch_artist=True, showmeans=True)
        colors = ["#4C72B0", "#55A868", "#C44E52", "#8172B3", "#CCB974"]
        for patch, color in zip(box["boxes"], colors * 3):
            patch.set_facecolor(color)
            patch.set_alpha(0.7)

        ax.set_title("2. Daily Demand Distribution by Product Category", fontsize=13, fontweight="bold", pad=12)
        ax.set_xlabel("Category", fontsize=11)
        ax.set_ylabel("Observed Daily Demand Units", fontsize=11)
        plt.xticks(rotation=15)
        plt.tight_layout()
        plt.savefig(p2, dpi=300)
        plt.close(fig)
        saved_plots.append(str(p2))

        # -------------------------------------------------------------
        # Plot 3: Correlation heatmap
        # -------------------------------------------------------------
        p3 = self.plots_dir / "3_correlation_heatmap.png"
        fig, ax = plt.subplots(figsize=(8, 6.5))
        # Correlation across numeric inventory and price metrics
        inv_prod = self.df_inv.merge(self.df_prod[["product_id", "base_price", "cost_price"]], on="product_id", how="left")
        corr_cols = ["true_demand", "observed_units_sold", "opening_stock", "closing_stock", "units_received", "lost_sales_units", "base_price", "cost_price"]
        corr_matrix = inv_prod[[c for c in corr_cols if c in inv_prod.columns]].corr()
        
        cax = ax.matshow(corr_matrix, cmap="coolwarm", vmin=-1, vmax=1)
        fig.colorbar(cax, shrink=0.8)
        ticks = range(len(corr_matrix.columns))
        ax.set_xticks(ticks)
        ax.set_yticks(ticks)
        ax.set_xticklabels(corr_matrix.columns, rotation=45, ha="left", fontsize=9)
        ax.set_yticklabels(corr_matrix.columns, fontsize=9)

        # Annotate correlation values
        for i in range(len(corr_matrix.columns)):
            for j in range(len(corr_matrix.columns)):
                val = corr_matrix.iloc[i, j]
                ax.text(j, i, f"{val:.2f}", ha="center", va="center", color="white" if abs(val) > 0.5 else "black", fontsize=8)

        ax.set_title("3. Pearson Correlation Heatmap across Numerical Features", fontsize=12, fontweight="bold", pad=28)
        plt.tight_layout()
        plt.savefig(p3, dpi=300)
        plt.close(fig)
        saved_plots.append(str(p3))

        # -------------------------------------------------------------
        # Plot 4: Daily/weekly demand time-series plot
        # -------------------------------------------------------------
        p4 = self.plots_dir / "4_daily_weekly_demand_timeseries.png"
        fig, ax = plt.subplots(figsize=(12, 5))
        daily_total = self.df_inv.groupby("date")["true_demand"].sum().reset_index()
        daily_total = daily_total.sort_values("date")
        daily_total["rolling_7d"] = daily_total["true_demand"].rolling(7, min_periods=1).mean()

        ax.plot(daily_total["date"], daily_total["true_demand"], color="#999999", alpha=0.5, lw=1.2, label="Daily Aggregate Demand")
        ax.plot(daily_total["date"], daily_total["rolling_7d"], color="#1f77b4", lw=2.2, label="7-Day Trailing Moving Average")
        ax.set_title("4. Aggregate Retail Demand Time-Series Trajectory (2025)", fontsize=13, fontweight="bold", pad=12)
        ax.set_xlabel("Date", fontsize=11)
        ax.set_ylabel("Total Demand Units (All Products)", fontsize=11)
        ax.legend(loc="upper right", frameon=True)
        plt.tight_layout()
        plt.savefig(p4, dpi=300)
        plt.close(fig)
        saved_plots.append(str(p4))

        # -------------------------------------------------------------
        # Plot 5: Category-wise demand comparison (Revenue & Volume)
        # -------------------------------------------------------------
        p5 = self.plots_dir / "5_category_demand_comparison.png"
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
        
        sales_merged = self.df_sales.merge(self.df_prod[["product_id", "category_id"]], on="product_id", how="left")
        if self.df_cat is not None and "category_name" in self.df_cat.columns:
            sales_merged = sales_merged.merge(self.df_cat[["category_id", "category_name"]], on="category_id", how="left")
            cat_name_col = "category_name"
        else:
            cat_name_col = "category_id"

        cat_summary = sales_merged.groupby(cat_name_col).agg(
            total_revenue=("revenue", "sum"),
            total_units=("quantity", "sum")
        ).reset_index().sort_values("total_revenue", ascending=False)

        ax1.bar(cat_summary[cat_name_col], cat_summary["total_revenue"] / 1e6, color="#4C72B0", alpha=0.85)
        ax1.set_title("Category Revenue (Millions ₹)", fontsize=11, fontweight="bold")
        ax1.set_ylabel("Revenue (₹ Millions)", fontsize=10)
        ax1.tick_params(axis="x", rotation=20)

        ax2.bar(cat_summary[cat_name_col], cat_summary["total_units"] / 1e3, color="#55A868", alpha=0.85)
        ax2.set_title("Category Sales Volume (Thousands Units)", fontsize=11, fontweight="bold")
        ax2.set_ylabel("Units Sold (Thousands)", fontsize=10)
        ax2.tick_params(axis="x", rotation=20)

        fig.suptitle("5. Category-wise Performance Comparison (Revenue vs Physical Volume)", fontsize=13, fontweight="bold", y=1.02)
        plt.tight_layout()
        plt.savefig(p5, dpi=300, bbox_inches="tight")
        plt.close(fig)
        saved_plots.append(str(p5))

        # -------------------------------------------------------------
        # Plot 6: Price versus demand scatterplot
        # -------------------------------------------------------------
        p6 = self.plots_dir / "6_price_vs_demand_scatterplot.png"
        fig, ax = plt.subplots(figsize=(9, 5.5))
        
        # Product-level aggregate: mean daily demand vs base price
        prod_agg = self.df_inv.groupby("product_id")["true_demand"].mean().reset_index()
        prod_agg = prod_agg.merge(self.df_prod[["product_id", "product_name", "base_price"]], on="product_id", how="left")

        scatter = ax.scatter(prod_agg["base_price"], prod_agg["true_demand"], s=100, c="#d62728", alpha=0.75, edgecolors="black")
        
        for _, row in prod_agg.iterrows():
            ax.annotate(row["product_id"], (row["base_price"], row["true_demand"]), xytext=(5, 5), textcoords="offset points", fontsize=8)

        # Linear trendline
        m, b = np.polyfit(prod_agg["base_price"], prod_agg["true_demand"], 1)
        x_trend = np.linspace(prod_agg["base_price"].min(), prod_agg["base_price"].max(), 100)
        ax.plot(x_trend, m * x_trend + b, color="#333333", linestyle="--", label=f"Trendline (slope: {m:.4f})")

        ax.set_title("6. Product Price Elasticity: Base Price vs Average Daily Demand", fontsize=13, fontweight="bold", pad=12)
        ax.set_xlabel("Catalog Base Price (₹)", fontsize=11)
        ax.set_ylabel("Average Daily True Demand (Units)", fontsize=11)
        ax.legend(frameon=True)
        plt.tight_layout()
        plt.savefig(p6, dpi=300)
        plt.close(fig)
        saved_plots.append(str(p6))

        return saved_plots


def run_eda():
    engine = EDAEngine()
    engine.load_data()
    stats_data = engine.compute_statistical_summary()
    plots = engine.generate_all_plots()
    print("EDA Generation Complete!")
    print(f"Generated {len(plots)} publication-quality figures in {engine.plots_dir}")
    for p in plots:
        print(f"  - {Path(p).name}")
    return stats_data, plots


if __name__ == "__main__":
    run_eda()
