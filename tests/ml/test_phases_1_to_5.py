"""
Automated Integration and Regression Tests for Phases 1 to 5.
Validates:
- Phase 1: DatasetValidator integrity checks and output files.
- Phase 1: EDAEngine statistical distributions and visualization outputs.
- Phase 2: FeatureEngineeringService zero-leakage invariant.
- Phase 3: Expanding-window CV records and model comparison metrics.
- Phase 4: Hyperparameter tuning and feature ablation outputs.
- Phase 5: Multi-metric regression evaluation and permutation feature importance.
"""

import json
from pathlib import Path
import pytest
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_phase_1_dataset_validator_artifacts_exist():
    report_file = PROJECT_ROOT / "artifacts" / "reports" / "data_quality_report.json"
    summary_file = PROJECT_ROOT / "artifacts" / "reports" / "dataset_summary.csv"
    
    assert report_file.exists(), "data_quality_report.json must exist"
    assert summary_file.exists(), "dataset_summary.csv must exist"
    
    with open(report_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert "time_series_continuity" in data
    assert data["time_series_continuity"]["all_products_continuous"] is True


def test_phase_1_eda_plots_exist():
    plots_dir = PROJECT_ROOT / "artifacts" / "plots"
    expected_plots = [
        "1_demand_distribution_histogram.png",
        "2_category_wise_boxplot.png",
        "3_correlation_heatmap.png",
        "4_daily_weekly_demand_timeseries.png",
        "5_category_demand_comparison.png",
        "6_price_vs_demand_scatterplot.png"
    ]
    for p in expected_plots:
        plot_path = plots_dir / p
        assert plot_path.exists(), f"Plot {p} must exist"
        assert plot_path.stat().st_size > 1000, f"Plot {p} must not be empty"


def test_phase_2_feature_service_zero_leakage():
    audit_file = PROJECT_ROOT / "artifacts" / "reports" / "feature_pipeline_audit.json"
    assert audit_file.exists(), "feature_pipeline_audit.json must exist"
    with open(audit_file, "r", encoding="utf-8") as f:
        audit = json.load(f)
    assert audit["audit_metrics"]["zero_target_leakage_verified"] is True
    assert len(audit["audit_metrics"]["safety_violations"]) == 0


def test_phase_3_model_comparison_results():
    comp_file = PROJECT_ROOT / "artifacts" / "metrics" / "model_comparison.csv"
    assert comp_file.exists(), "model_comparison.csv must exist"
    df = pd.read_csv(comp_file)
    assert len(df) >= 7, "Must compare at least 7 candidate models"
    assert "cv_mae_mean" in df.columns
    assert "cv_rmse_mean" in df.columns
    assert "cv_wape_mean" in df.columns
    # Ensure best model has MAE < 2.5
    assert df["cv_mae_mean"].min() < 2.5


def test_phase_4_ablation_and_tuning_results():
    ablation_file = PROJECT_ROOT / "artifacts" / "experiments" / "ablation_results.csv"
    tuning_file = PROJECT_ROOT / "artifacts" / "experiments" / "best_hyperparameters.json"
    plot_file = PROJECT_ROOT / "artifacts" / "plots" / "ablation_comparison.png"
    
    assert ablation_file.exists(), "ablation_results.csv must exist"
    assert tuning_file.exists(), "best_hyperparameters.json must exist"
    assert plot_file.exists(), "ablation_comparison.png must exist"
    
    df_ab = pd.read_csv(ablation_file)
    assert len(df_ab) == 8, "Must have exactly 8 ablation experiments (E1 to E8)"


def test_phase_5_evaluation_metrics_and_importance():
    metrics_file = PROJECT_ROOT / "artifacts" / "metrics" / "test_metrics.json"
    errors_file = PROJECT_ROOT / "artifacts" / "metrics" / "prediction_errors.csv"
    importance_file = PROJECT_ROOT / "artifacts" / "metrics" / "feature_importance.csv"
    
    assert metrics_file.exists(), "test_metrics.json must exist"
    assert errors_file.exists(), "prediction_errors.csv must exist"
    assert importance_file.exists(), "feature_importance.csv must exist"
    
    with open(metrics_file, "r", encoding="utf-8") as f:
        m = json.load(f)
    assert "test_uncensored_mae" in m
    assert "test_uncensored_rmse" in m
    assert "test_uncensored_wape" in m
    assert "test_uncensored_mbe_bias" in m
    assert "error_analysis" in m
    
    df_imp = pd.read_csv(importance_file)
    assert not df_imp.empty
    assert "importance_mean_mae_drop" in df_imp.columns
