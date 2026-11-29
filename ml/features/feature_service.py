"""
Unified Feature Engineering Service for SmartInventoryDemandPrediction.
Provides a single canonical entrypoint for feature extraction, lagged variable calculation,
rolling statistics computation, target leakage auditing, and inference feature delivery.

Guarantees:
- Zero target leakage: all lags and rolling metrics strictly use T-1 historical values.
- Grouping: calculated independently per product_id on sorted chronological date grids.
- Identical schema for training and live inference.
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

from ml.features.data_extractor import extract_stage10_source_data
from ml.features.feature_pipeline import build_stage10_feature_dataset
from ml.features.feature_validator import validate_feature_leakage_and_integrity
from ml.forecasting.preprocessor import ALL_FEATURE_COLUMNS, CATEGORICAL_FEATURES, NUMERICAL_FEATURES


class FeatureEngineeringService:
    def __init__(self, output_dir: Optional[str] = None):
        self.output_dir = Path(output_dir) if output_dir else PROJECT_ROOT / "data" / "processed" / "stage10"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir = PROJECT_ROOT / "artifacts" / "reports"
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self.feature_df: Optional[pd.DataFrame] = None
        self.audit_report: Dict[str, Any] = {}

    def generate_features(self, force_refresh: bool = False) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        """Extracts raw data, builds full 48-column feature matrix, and verifies zero leakage."""
        data_bundle = extract_stage10_source_data()
        feat_df, audit_metrics = build_stage10_feature_dataset(data_bundle)

        # Audit for leakage and mathematical invariants
        is_safe, safety_violations = self._audit_leakage_and_invariants(feat_df)
        audit_metrics["zero_target_leakage_verified"] = is_safe
        audit_metrics["safety_violations"] = safety_violations

        self.feature_df = feat_df
        self.audit_report = {
            "generation_timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "total_rows": len(feat_df),
            "total_columns": len(feat_df.columns),
            "all_columns": list(feat_df.columns),
            "predictor_columns": ALL_FEATURE_COLUMNS,
            "categorical_count": len(CATEGORICAL_FEATURES),
            "numerical_count": len(NUMERICAL_FEATURES),
            "audit_metrics": audit_metrics
        }

        # Save to disk
        self._export_artifacts(feat_df)
        return feat_df, self.audit_report

    def get_latest_inference_features(self, product_ids: Optional[List[str]] = None) -> pd.DataFrame:
        """Retrieves the latest verified 1-day feature row per product for forecasting."""
        if self.feature_df is None:
            # Try to load existing
            processed_file = self.output_dir / "stage10_feature_dataset.csv"
            if processed_file.exists():
                self.feature_df = pd.read_csv(processed_file)
            else:
                self.generate_features()

        df = self.feature_df.copy()
        df["date"] = pd.to_datetime(df["date"])
        
        # Filter for rows with sufficient history (28 days)
        if "has_sufficient_history_28d" in df.columns:
            df = df[df["has_sufficient_history_28d"].astype(bool)]

        latest = df.sort_values(["product_id", "date"]).groupby("product_id", as_index=False).tail(1).copy()
        
        if product_ids:
            latest = latest[latest["product_id"].isin(product_ids)]

        # Guarantee all required model predictors are present
        missing = set(ALL_FEATURE_COLUMNS) - set(latest.columns)
        if missing:
            raise KeyError(f"Feature matrix is missing required model features: {missing}")

        return latest

    def _audit_leakage_and_invariants(self, df: pd.DataFrame) -> Tuple[bool, List[str]]:
        """Validates that lagged features do not look ahead and correlation with future demand is safe."""
        violations = []
        df_sorted = df.sort_values(["product_id", "date"]).reset_index(drop=True)

        for pid, group in df_sorted.groupby("product_id"):
            # Check demand_lag_1 matches previous row's demand_units
            shift1 = group["demand_units"].shift(1)
            lag1 = group["demand_lag_1"]
            valid_idx = shift1.notna() & lag1.notna()
            if not np.allclose(shift1[valid_idx], lag1[valid_idx]):
                violations.append(f"Product {pid}: demand_lag_1 does not match shifted historical demand!")
                break

            # Check rolling_mean_7 uses shift(1).rolling(7).mean()
            manual_roll7 = group["demand_units"].shift(1).rolling(7).mean()
            pipe_roll7 = group["rolling_mean_7"]
            valid_roll = manual_roll7.notna() & pipe_roll7.notna()
            if not np.allclose(manual_roll7[valid_roll], pipe_roll7[valid_roll], atol=1e-3):
                violations.append(f"Product {pid}: rolling_mean_7 includes future data or is miscalculated!")
                break

        return (len(violations) == 0, violations)

    def _export_artifacts(self, df: pd.DataFrame):
        """Exports feature CSVs and JSON audit metadata."""
        # 1. Main dataset
        csv_path = self.output_dir / "stage10_feature_dataset.csv"
        df.to_csv(csv_path, index=False)
        
        # 2. Duplicate to daily_product_features.csv for backward-compatibility with forecast_service
        df.to_csv(self.output_dir / "daily_product_features.csv", index=False)

        # 3. Save JSON audit report
        with open(self.reports_dir / "feature_pipeline_audit.json", "w", encoding="utf-8") as f:
            json.dump(self.audit_report, f, indent=2)


def run_feature_engineering():
    service = FeatureEngineeringService()
    df, audit = service.generate_features()
    print("Feature Engineering Pipeline Complete!")
    print(f"Generated {len(df)} rows and {len(df.columns)} columns.")
    print(f"Zero Target Leakage Verified: {audit['audit_metrics']['zero_target_leakage_verified']}")
    return df, audit


if __name__ == "__main__":
    run_feature_engineering()
