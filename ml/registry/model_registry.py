"""
Centralized Model Registry & Artifact Management Service for SmartInventoryDemandPrediction.
Implements:
- Semantic model version tracking (e.g. v1.0.0, v1.1.0)
- Immutable metadata tracking (model name, version, training timestamp, dataset ID, schema version, metrics)
- Pre-registration artifact validation (dummy inference check, non-negative prediction check)
- Atomic model artifact replacement (write-to-temp then atomic rename)
- Active model retrieval, promotion, and loading error handling
"""

import os
import sys
import json
import shutil
import tempfile
import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
import joblib
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.forecasting.preprocessor import ALL_FEATURE_COLUMNS, CATEGORICAL_FEATURES, NUMERICAL_FEATURES


class ModelRegistry:
    def __init__(self, models_dir: Optional[str] = None):
        self.models_dir = Path(models_dir) if models_dir else PROJECT_ROOT / "artifacts" / "models"
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.registry_file = self.models_dir / "model_registry.json"
        self._init_registry()

    def _init_registry(self):
        """Initializes registry index if it does not exist."""
        if not self.registry_file.exists():
            initial_data = {
                "active_model_version": None,
                "registered_models": []
            }
            with open(self.registry_file, "w", encoding="utf-8") as f:
                json.dump(initial_data, f, indent=2)

    def _load_registry_data(self) -> Dict[str, Any]:
        with open(self.registry_file, "r", encoding="utf-8") as f:
            return json.load(f)

    def _save_registry_data(self, data: Dict[str, Any]):
        # Write to temp file then replace atomically
        tmp_fd, tmp_path = tempfile.mkstemp(dir=str(self.models_dir), suffix=".tmp")
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        shutil.move(tmp_path, self.registry_file)

    def validate_model_artifact(self, model: BaseEstimator) -> bool:
        """Validates model artifact against schema with a synthetic test vector."""
        if not hasattr(model, "predict"):
            raise ValueError("Model artifact must implement standard scikit-learn .predict() method.")

        # Create minimal 1-row synthetic dataframe matching ALL_FEATURE_COLUMNS
        sample_dict = {}
        for c in CATEGORICAL_FEATURES:
            sample_dict[c] = ["PROD_001" if c == "product_id" else "CAT_01" if c == "category_id" else "High"]
        for c in NUMERICAL_FEATURES:
            sample_dict[c] = [10.0]

        df_dummy = pd.DataFrame(sample_dict)
        try:
            preds = model.predict(df_dummy)
            if len(preds) != 1:
                raise ValueError("Inference returned invalid output length.")
            if preds[0] < 0:
                raise ValueError("Model produced negative demand prediction.")
            return True
        except Exception as e:
            raise ValueError(f"Model artifact validation failed: {str(e)}")

    def register_model(
        self,
        model: BaseEstimator,
        model_name: str,
        version: str,
        metrics: Dict[str, float],
        hyperparameters: Dict[str, Any],
        training_dataset_id: str = "stage10_mature_v1",
        feature_schema_version: str = "1.0.0",
        set_active: bool = True
    ) -> Dict[str, Any]:
        """Atomically serializes model artifact, validates it, and logs metadata."""
        # 1. Pre-validation
        self.validate_model_artifact(model)

        # 2. Atomic serialization
        artifact_filename = f"{model_name}_{version}.joblib"
        target_path = self.models_dir / artifact_filename

        tmp_fd, tmp_joblib = tempfile.mkstemp(dir=str(self.models_dir), suffix=".joblib.tmp")
        os.close(tmp_fd)
        joblib.dump(model, tmp_joblib)
        shutil.move(tmp_joblib, target_path)

        # 3. Create metadata entry
        entry = {
            "model_name": model_name,
            "version": version,
            "status": "ACTIVE" if set_active else "STAGED",
            "registered_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "training_dataset_id": training_dataset_id,
            "feature_schema_version": feature_schema_version,
            "feature_count": len(ALL_FEATURE_COLUMNS),
            "features_used": ALL_FEATURE_COLUMNS,
            "hyperparameters": hyperparameters,
            "evaluation_metrics": metrics,
            "artifact_file": artifact_filename,
            "artifact_path": str(target_path)
        }

        # 4. Update registry index
        reg = self._load_registry_data()
        # Retire previously active models if setting active
        if set_active:
            for m in reg["registered_models"]:
                if m["status"] == "ACTIVE":
                    m["status"] = "ARCHIVED"
            reg["active_model_version"] = version

            # Also maintain active copy for backward compatibility
            active_copy = self.models_dir / "best_forecasting_model.joblib"
            shutil.copyfile(target_path, active_copy)
            # Also keep processed stage11 copy in sync
            stage11_dir = PROJECT_ROOT / "data" / "processed" / "stage11"
            if stage11_dir.exists():
                shutil.copyfile(target_path, stage11_dir / "best_forecasting_model.joblib")

        reg["registered_models"].append(entry)
        self._save_registry_data(reg)
        return entry

    def get_active_model(self) -> Tuple[BaseEstimator, Dict[str, Any]]:
        """Loads and returns active model and its metadata."""
        reg = self._load_registry_data()
        active_ver = reg.get("active_model_version")
        if not active_ver:
            raise RuntimeError("No active model registered in ModelRegistry.")

        active_meta = None
        for m in reg["registered_models"]:
            if m["version"] == active_ver and m["status"] == "ACTIVE":
                active_meta = m
                break

        if not active_meta:
            raise RuntimeError(f"Active model version '{active_ver}' metadata not found.")

        artifact_path = Path(active_meta["artifact_path"])
        if not artifact_path.exists():
            # Try relative to models dir
            artifact_path = self.models_dir / active_meta["artifact_file"]
            if not artifact_path.exists():
                raise FileNotFoundError(f"Model artifact file not found: {artifact_path}")

        try:
            model = joblib.load(artifact_path)
            return model, active_meta
        except Exception as e:
            raise RuntimeError(f"Failed to load active model artifact: {str(e)}")

    def list_models(self) -> List[Dict[str, Any]]:
        """Returns all registered models."""
        return self._load_registry_data().get("registered_models", [])

    def get_model_status_summary(self) -> Dict[str, Any]:
        """Returns human-readable active model status for dashboard and APIs."""
        reg = self._load_registry_data()
        active_ver = reg.get("active_model_version")
        for m in reg.get("registered_models", []):
            if m["version"] == active_ver:
                return {
                    "active_model_name": m["model_name"],
                    "active_version": m["version"],
                    "status": m["status"],
                    "last_trained_date": m["registered_at"],
                    "training_dataset_id": m["training_dataset_id"],
                    "feature_schema_version": m["feature_schema_version"],
                    "test_mae": m["evaluation_metrics"].get("test_mae") or m["evaluation_metrics"].get("mae"),
                    "test_wape": m["evaluation_metrics"].get("test_wape") or m["evaluation_metrics"].get("wape")
                }
        return {"status": "NO_ACTIVE_MODEL"}


def run_model_registry_initialization():
    registry = ModelRegistry()
    # Check if best model exists and register it as v1.0.0 baseline
    source_model_path = PROJECT_ROOT / "data" / "processed" / "stage11" / "best_forecasting_model.joblib"
    if source_model_path.exists():
        model = joblib.load(source_model_path)
        metrics_file = PROJECT_ROOT / "artifacts" / "metrics" / "test_metrics.json"
        metrics = {}
        if metrics_file.exists():
            with open(metrics_file, "r") as f:
                metrics = json.load(f)

        params_file = PROJECT_ROOT / "artifacts" / "experiments" / "best_hyperparameters.json"
        params = {}
        if params_file.exists():
            with open(params_file, "r") as f:
                params = json.load(f).get("hist_gradient_boosting", {})

        meta = registry.register_model(
            model=model,
            model_name="HistGradientBoostingRegressor",
            version="v1.0.0",
            metrics=metrics,
            hyperparameters=params,
            set_active=True
        )
        print("Model Registry initialized! Registered version:", meta["version"])
        print("Active model status:", registry.get_model_status_summary())
        return meta
    else:
        print("No source model found to register.")
        return None


if __name__ == "__main__":
    run_model_registry_initialization()
