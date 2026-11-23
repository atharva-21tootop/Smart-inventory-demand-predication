import os
import pandas as pd
import joblib
from pathlib import Path
from typing import Tuple, Dict
from ml.forecasting.preprocessor import ALL_FEATURE_COLUMNS

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FEATURES_CSV = PROJECT_ROOT / "data" / "processed" / "stage10" / "daily_product_features.csv"
MODEL_PATH = PROJECT_ROOT / "data" / "processed" / "stage11" / "best_forecasting_model.joblib"

def load_features() -> pd.DataFrame:
    """Load the stage10 daily product features.
    Returns a DataFrame with at least columns:
    - product_id
    - date (feature date)
    - feature columns used by the model
    """
    return pd.read_csv(FEATURES_CSV)

def load_model() -> any:
    """Load the trained forecasting model.
    Returns the model object compatible with .predict().
    """
    return joblib.load(MODEL_PATH)

def generate_forecasts() -> Tuple[pd.DataFrame, Dict[str, str]]:
    """Generate one‑day‑ahead forecasts for each product.
    Returns a tuple of (forecast_df, meta) where forecast_df has columns:
    - product_id
    - forecast_date (target date = feature_date + 1 day)
    - forecast_qty (predicted demand)
    The meta dict includes any notes about data windows.
    """
    features = load_features()
    model = load_model()
    # Ensure date column is datetime
    features = features.copy()
    features["date"] = pd.to_datetime(features["date"])
    # Predict using model (assumes model works directly on DataFrame without target column)
    missing = sorted(set(ALL_FEATURE_COLUMNS) - set(features.columns))
    if missing:
        raise ValueError(f"Stage 10 dataset is missing model features: {missing}")
    if "has_sufficient_history_28d" in features.columns:
        features = features[features["has_sufficient_history_28d"].astype(bool)]
    latest = features.sort_values(["product_id", "date"]).groupby(
        "product_id", as_index=False, sort=False
    ).tail(1).copy()
    if latest.empty:
        raise ValueError("No products have enough history for demand forecasting")
    X = latest[ALL_FEATURE_COLUMNS]
    preds = model.predict(X)
    # Build forecast DataFrame
    forecast_df = pd.DataFrame({
        "product_id": latest["product_id"],
        "forecast_date": latest["date"] + pd.Timedelta(days=1),
        "forecast_qty": preds,
    })
    meta = {"generated_on": pd.Timestamp.now().isoformat(), "feature_rows": len(latest)}
    return forecast_df, meta
