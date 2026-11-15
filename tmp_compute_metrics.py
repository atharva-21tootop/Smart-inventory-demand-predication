
import pandas as pd
import math
import sys

csv_path = r'C:\Users\kshir\.gemini\antigravity\scratch\SmartInventoryDemandPrediction\data\processed\stage11\test_predictions.csv'
parquet_path = r'C:\Users\kshir\.gemini\antigravity\scratch\SmartInventoryDemandPrediction\data\processed\stage11\test_predictions.parquet'

required = [
    "product_id",
    "date",
    "actual_demand",
    "predicted_demand",
    "is_target_censored"
]

def load_and_prepare(path, file_type):
    try:
        df = pd.read_csv(path) if file_type == "csv" else pd.read_parquet(path)
    except Exception as e:
        raise RuntimeError(f"{file_type} loading error: {e}")

    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{file_type} missing columns: {missing}")

    df = df.copy()

    df["product_id"] = df["product_id"].astype("string").str.strip()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")

    if df["product_id"].isna().any() or df["date"].isna().any():
        raise ValueError(f"{file_type} contains missing product IDs or invalid dates")

    df["date"] = df["date"].dt.strftime("%Y-%m-%d")

    for col in ["actual_demand", "predicted_demand"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
        if df[col].isna().any():
            raise ValueError(f"{file_type} has invalid values in {col}")
        if not df[col].map(math.isfinite).all():
            raise ValueError(f"{file_type} has non-finite values in {col}")

    df["is_target_censored"] = (
        df["is_target_censored"]
        .astype(str).str.strip().str.lower()
        .map({"true": True, "false": False})
    )

    if df["is_target_censored"].isna().any():
        raise ValueError(f"{file_type} has invalid censor flags")

    keys = ["product_id", "date"]
    if df.duplicated(keys).any():
        raise ValueError(f"{file_type} has duplicate product/date rows")

    return df


def compute_metrics(df):
    unc = df[df["is_target_censored"] == False]

    actual = unc["actual_demand"].astype(float)
    pred = unc["predicted_demand"].astype(float)

    n = len(unc)

    if n == 0:
        return n, float("nan"), float("nan"), float("nan"), float("nan")

    abs_err = (actual - pred).abs()

    mae = abs_err.mean()
    rmse = math.sqrt(((actual - pred) ** 2).mean())

    actual_sum = actual.sum()
    wape = abs_err.sum() / actual_sum if actual_sum != 0 else float("nan")

    bias = (pred - actual).mean()

    return n, mae, rmse, wape, bias


try:
    df_csv = load_and_prepare(csv_path, "csv")
    df_parquet = load_and_prepare(parquet_path, "parquet")

    keys = ["product_id", "date"]

    # Check that both files contain exactly the same product/date rows.
    comparison = df_csv.merge(
        df_parquet,
        on=keys,
        how="outer",
        suffixes=("_csv", "_parquet"),
        indicator=True,
        validate="one_to_one"
    )

    if not (comparison["_merge"] == "both").all():
        raise ValueError("CSV and Parquet have different product/date rows")

    # Check actual demand values.
    actual_diff = (
        comparison["actual_demand_csv"]
        - comparison["actual_demand_parquet"]
    ).abs().max()

    if actual_diff > 1e-9:
        raise ValueError("Actual demand values do not match")

    # Check censor flags.
    if not (
        comparison["is_target_censored_csv"]
        == comparison["is_target_censored_parquet"]
    ).all():
        raise ValueError("Censor flags do not match")

    # Compare prediction precision.
    max_prediction_difference = (
        comparison["predicted_demand_csv"]
        - comparison["predicted_demand_parquet"]
    ).abs().max()

    csv_metrics = compute_metrics(df_csv)
    parquet_metrics = compute_metrics(df_parquet)

    metric_names = ["Rows", "MAE", "RMSE", "WAPE", "Bias"]

    print("\nDATA VALIDATION: PASSED")
    print("CSV rows:", len(df_csv))
    print("Parquet rows:", len(df_parquet))
    print("Actual demand maximum difference:", actual_diff)
    print("Maximum prediction difference:", max_prediction_difference)

    print("\nROUNDED CSV METRICS")
    for name, value in zip(metric_names, csv_metrics):
        print(name, ":", value)

    print("\nUNROUNDED PARQUET METRICS")
    for name, value in zip(metric_names, parquet_metrics):
        print(name, ":", value)

    print("\nMETRIC DIFFERENCES (CSV - PARQUET)")
    for name, csv_value, parquet_value in zip(
        metric_names, csv_metrics, parquet_metrics
    ):
        if isinstance(csv_value, (int, float)) and isinstance(parquet_value, (int, float)):
            print(name, ":", csv_value - parquet_value)

except Exception as e:
    print("\nVERIFICATION FAILED:", e)
    sys.exit(1)
