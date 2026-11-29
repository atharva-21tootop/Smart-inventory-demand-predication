"""
Model Monitoring & Data Drift Service for SmartInventoryDemandPrediction.
Detects:
- Prediction distribution drift
- Real-time MAE, WAPE, and Prediction Bias (MBE) tracking
- Kolmogorov-Smirnov (KS) test for feature distribution shifts
- Population Stability Index (PSI) on key input features
- Automated retraining diagnostic recommendations (without uncontrolled automatic triggering)

Outputs:
- artifacts/monitoring/monitoring_report.json
- artifacts/monitoring/prediction_tracking.csv
- artifacts/plots/drift_feature_distributions.png
"""

import os
import sys
import json
import tempfile
import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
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

from ml.forecasting.data_loader import load_forecasting_dataset
from ml.forecasting.preprocessor import split_chronological_partitions


class DriftMonitor:
    def __init__(self, output_dir: Optional[str] = None):
        self.output_dir = Path(output_dir) if output_dir else PROJECT_ROOT / "artifacts" / "monitoring"
        self.plots_dir = PROJECT_ROOT / "artifacts" / "plots"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.plots_dir.mkdir(parents=True, exist_ok=True)

        # Load reference baseline (train) and production/test monitoring dataset
        df_all, _ = load_forecasting_dataset(mature_only=True)
        splits = split_chronological_partitions(df_all)
        self.baseline_df = splits["train"]
        self.monitoring_df = splits["test"]

    @staticmethod
    def calculate_psi(expected: np.ndarray, actual: np.ndarray, num_buckets: int = 10) -> float:
        """Calculates Population Stability Index (PSI) between baseline and monitoring arrays."""
        # Handle zero variance or small samples safely
        if len(expected) < 10 or len(actual) < 10 or np.all(expected == expected[0]):
            return 0.0

        percentiles = np.linspace(0, 100, num_buckets + 1)
        # Calculate bucket thresholds based on expected (baseline)
        raw_bins = np.percentile(expected, percentiles)
        bins = np.unique(raw_bins)
        if len(bins) < 2:
            return 0.0
        bins[0] = -np.inf
        bins[-1] = np.inf

        expected_counts, _ = np.histogram(expected, bins=bins)
        actual_counts, _ = np.histogram(actual, bins=bins)

        # Smooth with epsilon to avoid division by zero
        eps = 1e-4
        expected_pct = (expected_counts + eps) / (len(expected) + eps * len(expected_counts))
        actual_pct = (actual_counts + eps) / (len(actual) + eps * len(actual_counts))

        psi_val = np.sum((actual_pct - expected_pct) * np.log(actual_pct / expected_pct))
        return float(np.round(psi_val, 4))

    def evaluate_feature_drift(self) -> Dict[str, Any]:
        """Calculates KS-test and PSI for core continuous features."""
        features_to_monitor = [
            "demand_lag_1", "demand_lag_7", "demand_lag_14",
            "rolling_mean_7", "rolling_mean_14", "rolling_std_7",
            "base_price", "prev_day_closing_stock"
        ]

        drift_results = {}
        high_drift_count = 0

        for feat in features_to_monitor:
            if feat in self.baseline_df.columns and feat in self.monitoring_df.columns:
                base_vals = self.baseline_df[feat].dropna().to_numpy(dtype=float)
                mon_vals = self.monitoring_df[feat].dropna().to_numpy(dtype=float)

                # 1. Two-sample Kolmogorov-Smirnov test
                ks_stat, ks_pvalue = stats.ks_2samp(base_vals, mon_vals)

                # 2. PSI calculation
                psi = self.calculate_psi(base_vals, mon_vals)

                # PSI classification: <0.1 Stable, 0.1-0.2 Warning, >0.2 Action Required
                if psi >= 0.20:
                    status = "SIGNIFICANT_DRIFT"
                    high_drift_count += 1
                elif psi >= 0.10:
                    status = "MODERATE_DRIFT"
                else:
                    status = "STABLE"

                drift_results[feat] = {
                    "ks_statistic": round(float(ks_stat), 4),
                    "ks_pvalue": round(float(ks_pvalue), 6),
                    "psi": psi,
                    "drift_status": status
                }

        return {
            "feature_drift_details": drift_results,
            "high_drift_feature_count": high_drift_count,
            "overall_drift_status": "ACTION_REQUIRED" if high_drift_count >= 3 else "STABLE_OR_MODERATE"
        }

    def evaluate_prediction_drift(self) -> Dict[str, Any]:
        """Tracks residual tracking metrics and rolling accuracy over the monitoring partition."""
        preds_file = PROJECT_ROOT / "artifacts" / "metrics" / "prediction_errors.csv"
        if not preds_file.exists():
            return {"error": "prediction_errors.csv not found"}

        df_preds = pd.read_csv(preds_file)
        uncens = df_preds[~df_preds["is_censored"]].copy()

        # Rolling 7-day performance tracking
        uncens["date"] = pd.to_datetime(uncens["date"])
        daily_perf = uncens.groupby("date").agg(
            actual_sum=("actual_demand", "sum"),
            predicted_sum=("predicted_demand", "sum"),
            daily_mae=("absolute_error", "mean"),
            daily_bias=("residual", "mean"),
            records=("actual_demand", "count")
        ).reset_index().sort_values("date")

        daily_perf["daily_wape"] = np.round(
            np.abs(daily_perf["actual_sum"] - daily_perf["predicted_sum"]) / (daily_perf["actual_sum"] + 1e-6), 4
        )
        daily_perf["rolling_7d_mae"] = np.round(daily_perf["daily_mae"].rolling(7, min_periods=1).mean(), 4)
        daily_perf["rolling_7d_wape"] = np.round(daily_perf["daily_wape"].rolling(7, min_periods=1).mean(), 4)

        # Save tracking CSV
        daily_perf.to_csv(self.output_dir / "prediction_tracking.csv", index=False)

        overall_mae = float(uncens["absolute_error"].mean())
        overall_wape = float(np.sum(uncens["absolute_error"]) / np.sum(uncens["actual_demand"]))
        overall_mbe = float(uncens["residual"].mean())

        return {
            "overall_monitoring_mae": round(overall_mae, 4),
            "overall_monitoring_wape": round(overall_wape, 4),
            "overall_prediction_bias_mbe": round(overall_mbe, 4),
            "monitoring_days_evaluated": int(len(daily_perf)),
            "monitoring_sample_count": int(len(uncens))
        }

    def generate_full_report(self) -> Dict[str, Any]:
        """Combines feature drift and prediction tracking into a formal monitoring report."""
        feature_drift = self.evaluate_feature_drift()
        pred_drift = self.evaluate_prediction_drift()

        # Retraining recommendation logic
        needs_retrain = False
        reasons = []

        if pred_drift.get("overall_monitoring_wape", 0) > 0.15:
            needs_retrain = True
            reasons.append("WAPE exceeded 15% threshold on recent observations.")
        if feature_drift.get("high_drift_feature_count", 0) >= 3:
            needs_retrain = True
            reasons.append(f"{feature_drift['high_drift_feature_count']} features exhibited PSI >= 0.20.")

        report = {
            "report_generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "baseline_window": f"{str(self.baseline_df['date'].min())} to {str(self.baseline_df['date'].max())}",
            "monitoring_window": f"{str(self.monitoring_df['date'].min())} to {str(self.monitoring_df['date'].max())}",
            "feature_drift_summary": feature_drift,
            "prediction_performance_summary": pred_drift,
            "retraining_recommendation": {
                "recommend_retraining": needs_retrain,
                "urgency": "HIGH" if needs_retrain else "NONE",
                "reasons": reasons if reasons else ["Model performance and input distributions remain within acceptable operating thresholds."]
            }
        }

        # Save monitoring report JSON
        with open(self.output_dir / "monitoring_report.json", "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

        # Plot Drift distributions for top 2 features
        self._plot_feature_drift()
        return report

    def _plot_feature_drift(self):
        """Plots distribution comparison of top features between baseline and monitoring."""
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))

        base_lag1 = self.baseline_df["demand_lag_1"].dropna()
        mon_lag1 = self.monitoring_df["demand_lag_1"].dropna()

        ax1.hist(base_lag1, bins=25, alpha=0.5, density=True, color="#1f77b4", label="Baseline (Train)")
        ax1.hist(mon_lag1, bins=25, alpha=0.5, density=True, color="#ff7f0e", label="Monitoring (Test)")
        ax1.set_title("Distribution: demand_lag_1", fontsize=11, fontweight="bold")
        ax1.set_xlabel("Units")
        ax1.legend()

        base_roll7 = self.baseline_df["rolling_mean_7"].dropna()
        mon_roll7 = self.monitoring_df["rolling_mean_7"].dropna()

        ax2.hist(base_roll7, bins=25, alpha=0.5, density=True, color="#1f77b4", label="Baseline (Train)")
        ax2.hist(mon_roll7, bins=25, alpha=0.5, density=True, color="#2ca02c", label="Monitoring (Test)")
        ax2.set_title("Distribution: rolling_mean_7", fontsize=11, fontweight="bold")
        ax2.set_xlabel("Units")
        ax2.legend()

        fig.suptitle("Feature Distribution Drift Check (Baseline vs Monitoring Partition)", fontsize=12, fontweight="bold", y=1.02)
        plt.tight_layout()
        plt.savefig(self.plots_dir / "drift_feature_distributions.png", dpi=300, bbox_inches="tight")
        plt.close(fig)


def run_monitoring():
    monitor = DriftMonitor()
    report = monitor.generate_full_report()
    print("Model Monitoring Completed!")
    print(f"Overall Drift Status: {report['feature_drift_summary']['overall_drift_status']}")
    print(f"Retrain Recommended: {report['retraining_recommendation']['recommend_retraining']}")
    print(f"Report saved to: {monitor.output_dir / 'monitoring_report.json'}")
    return report


if __name__ == "__main__":
    run_monitoring()
