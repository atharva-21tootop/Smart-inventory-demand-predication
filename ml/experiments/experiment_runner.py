"""
Comprehensive Experimentation, Hyperparameter Optimization, Feature Ablation,
and Model Evaluation Suite (Phases 3, 4, and 5).

Guarantees:
- Strict chronological expanding-window temporal validation inside Training.
- Validation split (2025-10-01 to 2025-11-15) used exclusively for model selection and ablation.
- Final Test split (2025-11-16 to 2025-12-31) held out untouched until final evaluation.
- Permutation feature importance on validation data.
- Generates all machine-readable CSVs, JSON reports, and publication-quality plots.
"""

import os
import sys
import time
import json
import tempfile
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional
import numpy as np
import pandas as pd
from sklearn.base import clone, BaseEstimator
from sklearn.inspection import permutation_importance

# Headless matplotlib configuration
os.environ["MPLCONFIGDIR"] = os.path.join(tempfile.gettempdir(), "matplotlib_cache")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.forecasting.data_loader import load_forecasting_dataset
from ml.forecasting.preprocessor import (
    split_chronological_partitions,
    extract_xy_and_censoring_mask,
    ALL_FEATURE_COLUMNS,
    CATEGORICAL_FEATURES,
    NUMERICAL_FEATURES,
    TRAIN_START_DATE,
    TRAIN_END_DATE,
    VAL_START_DATE,
    VAL_END_DATE,
    TEST_START_DATE,
    TEST_END_DATE
)
from ml.forecasting.baseline_models import get_all_baseline_models
from ml.forecasting.classical_models import (
    get_all_classical_pipelines,
    build_ridge_pipeline,
    build_random_forest_pipeline,
    build_hist_gradient_boosting_pipeline
)
from ml.forecasting.model_evaluator import calculate_metrics, evaluate_forecasts_with_censoring
from ml.forecasting.model_trainer import generate_expanding_window_cv_folds


class MLOrchestrator:
    def __init__(self):
        self.artifacts_dir = PROJECT_ROOT / "artifacts"
        self.plots_dir = self.artifacts_dir / "plots"
        self.experiments_dir = self.artifacts_dir / "experiments"
        self.metrics_dir = self.artifacts_dir / "metrics"
        self.models_dir = self.artifacts_dir / "models"
        
        for d in [self.plots_dir, self.experiments_dir, self.metrics_dir, self.models_dir]:
            d.mkdir(parents=True, exist_ok=True)

        # Load data bundle
        self.df_all, self.loader_metrics = load_forecasting_dataset(mature_only=True)
        self.splits = split_chronological_partitions(self.df_all)
        self.df_train = self.splits["train"]
        self.df_val = self.splits["val"]
        self.df_test = self.splits["test"]

    # =========================================================================
    # PHASE 3: Temporal Cross-Validation & Model Comparison
    # =========================================================================
    def run_phase_3_cv_and_comparison(self) -> pd.DataFrame:
        print("\n--- Running Phase 3: Temporal Cross-Validation & Model Comparison ---")
        baseline_models = get_all_baseline_models()
        classical_models = get_all_classical_pipelines(random_state=42)
        all_models = {**baseline_models, **classical_models}

        folds = generate_expanding_window_cv_folds(self.df_train, n_folds=3)
        cv_records = []
        model_summary = []

        for name, model in all_models.items():
            model_type = "classical_ml" if name in classical_models else "deterministic_baseline"
            fold_maes = []
            fold_rmses = []
            fold_wapes = []
            total_train_time = 0.0

            for fold_idx, (f_tr, f_ev) in enumerate(folds):
                X_tr, y_tr, cens_tr, _ = extract_xy_and_censoring_mask(f_tr)
                X_ev, y_ev, cens_ev, _ = extract_xy_and_censoring_mask(f_ev)

                uncens_tr = ~cens_tr
                m_clone = clone(model)

                t0 = time.time()
                m_clone.fit(X_tr[uncens_tr], y_tr[uncens_tr])
                t_fit = time.time() - t0
                total_train_time += t_fit

                preds = m_clone.predict(X_ev)
                uncens_ev = ~cens_ev
                metrics = calculate_metrics(y_ev[uncens_ev], preds[uncens_ev])

                fold_maes.append(metrics["mae"])
                fold_rmses.append(metrics["rmse"])
                fold_wapes.append(metrics["wape"])

                cv_records.append({
                    "model_name": name,
                    "model_type": model_type,
                    "fold_index": fold_idx + 1,
                    "train_start": str(f_tr["date"].min()),
                    "train_end": str(f_tr["date"].max()),
                    "val_start": str(f_ev["date"].min()),
                    "val_end": str(f_ev["date"].max()),
                    "mae": metrics["mae"],
                    "rmse": metrics["rmse"],
                    "wape": metrics["wape"],
                    "fit_time_sec": round(t_fit, 4)
                })

            model_summary.append({
                "model_name": name,
                "model_type": model_type,
                "cv_mae_mean": round(float(np.mean(fold_maes)), 4),
                "cv_mae_std": round(float(np.std(fold_maes)), 4),
                "cv_rmse_mean": round(float(np.mean(fold_rmses)), 4),
                "cv_wape_mean": round(float(np.mean(fold_wapes)), 4),
                "total_cv_training_time_sec": round(total_train_time, 3)
            })

        df_cv = pd.DataFrame(cv_records)
        df_summary = pd.DataFrame(model_summary).sort_values("cv_mae_mean").reset_index(drop=True)

        df_cv.to_csv(self.experiments_dir / "cross_validation_results.csv", index=False)
        df_summary.to_csv(self.metrics_dir / "model_comparison.csv", index=False)
        print(f"Phase 3 Complete: {len(all_models)} models evaluated across 3 expanding folds.")
        return df_summary

    # =========================================================================
    # PHASE 4: Hyperparameter Optimization & Feature Ablation
    # =========================================================================
    def run_phase_4_hyperparameter_tuning(self) -> Dict[str, Any]:
        print("\n--- Running Phase 4.1: Hyperparameter Optimization (Expanding CV) ---")
        folds = generate_expanding_window_cv_folds(self.df_train, n_folds=3)
        tuning_records = []
        best_configs = {}

        # 1. Ridge Tuning
        ridge_alphas = [0.1, 1.0, 10.0, 25.0, 50.0]
        best_ridge_score = float("inf")
        best_ridge_param = None
        for a in ridge_alphas:
            maes = []
            for f_tr, f_ev in folds:
                X_tr, y_tr, cens_tr, _ = extract_xy_and_censoring_mask(f_tr)
                X_ev, y_ev, cens_ev, _ = extract_xy_and_censoring_mask(f_ev)
                p = build_ridge_pipeline(alpha=a, random_state=42)
                p.fit(X_tr[~cens_tr], y_tr[~cens_tr])
                preds = p.predict(X_ev)
                maes.append(calculate_metrics(y_ev[~cens_ev], preds[~cens_ev])["mae"])
            mean_score = float(np.mean(maes))
            tuning_records.append({
                "model": "ridge",
                "param_name": "alpha",
                "param_value": str(a),
                "cv_mae": round(mean_score, 4)
            })
            if mean_score < best_ridge_score:
                best_ridge_score = mean_score
                best_ridge_param = {"alpha": a}
        best_configs["ridge"] = best_ridge_param

        # 2. Random Forest Tuning
        rf_configs = [
            {"n_estimators": 50, "max_depth": 8, "min_samples_leaf": 5},
            {"n_estimators": 100, "max_depth": 10, "min_samples_leaf": 5},
            {"n_estimators": 100, "max_depth": 14, "min_samples_leaf": 2}
        ]
        best_rf_score = float("inf")
        best_rf_param = None
        for cfg in rf_configs:
            maes = []
            for f_tr, f_ev in folds:
                X_tr, y_tr, cens_tr, _ = extract_xy_and_censoring_mask(f_tr)
                X_ev, y_ev, cens_ev, _ = extract_xy_and_censoring_mask(f_ev)
                p = build_random_forest_pipeline(
                    n_estimators=cfg["n_estimators"],
                    max_depth=cfg["max_depth"],
                    min_samples_leaf=cfg["min_samples_leaf"],
                    random_state=42
                )
                p.fit(X_tr[~cens_tr], y_tr[~cens_tr])
                preds = p.predict(X_ev)
                maes.append(calculate_metrics(y_ev[~cens_ev], preds[~cens_ev])["mae"])
            mean_score = float(np.mean(maes))
            tuning_records.append({
                "model": "random_forest",
                "param_name": "config",
                "param_value": json.dumps(cfg),
                "cv_mae": round(mean_score, 4)
            })
            if mean_score < best_rf_score:
                best_rf_score = mean_score
                best_rf_param = cfg
        best_configs["random_forest"] = best_rf_param

        # 3. HistGradientBoosting Tuning
        hgb_configs = [
            {"learning_rate": 0.03, "max_iter": 100, "max_depth": 6, "l2_regularization": 1.0},
            {"learning_rate": 0.05, "max_iter": 150, "max_depth": 8, "l2_regularization": 1.0},
            {"learning_rate": 0.08, "max_iter": 150, "max_depth": 10, "l2_regularization": 2.0}
        ]
        best_hgb_score = float("inf")
        best_hgb_param = None
        for cfg in hgb_configs:
            maes = []
            for f_tr, f_ev in folds:
                X_tr, y_tr, cens_tr, _ = extract_xy_and_censoring_mask(f_tr)
                X_ev, y_ev, cens_ev, _ = extract_xy_and_censoring_mask(f_ev)
                p = build_hist_gradient_boosting_pipeline(
                    learning_rate=cfg["learning_rate"],
                    max_iter=cfg["max_iter"],
                    max_depth=cfg["max_depth"],
                    l2_regularization=cfg["l2_regularization"],
                    random_state=42
                )
                p.fit(X_tr[~cens_tr], y_tr[~cens_tr])
                preds = p.predict(X_ev)
                maes.append(calculate_metrics(y_ev[~cens_ev], preds[~cens_ev])["mae"])
            mean_score = float(np.mean(maes))
            tuning_records.append({
                "model": "hist_gradient_boosting",
                "param_name": "config",
                "param_value": json.dumps(cfg),
                "cv_mae": round(mean_score, 4)
            })
            if mean_score < best_hgb_score:
                best_hgb_score = mean_score
                best_hgb_param = cfg
        best_configs["hist_gradient_boosting"] = best_hgb_param

        pd.DataFrame(tuning_records).to_csv(self.experiments_dir / "hyperparameter_results.csv", index=False)
        with open(self.experiments_dir / "best_hyperparameters.json", "w", encoding="utf-8") as f:
            json.dump(best_configs, f, indent=2)

        print(f"Phase 4.1 Complete: Best parameters identified. HGB CV MAE = {best_hgb_score:.4f}")
        return best_configs

    def run_phase_4_ablation_experiments(self) -> pd.DataFrame:
        print("\n--- Running Phase 4.2: Feature Ablation Experiments (E1 to E8 on Validation) ---")
        X_tr, y_tr, cens_tr, _ = extract_xy_and_censoring_mask(self.df_train)
        X_va, y_va, cens_va, _ = extract_xy_and_censoring_mask(self.df_val)
        uncens_tr = ~cens_tr
        uncens_va = ~cens_va

        # Define 8 feature ablation groups
        ablation_defs = {
            "E1_Full_Features": ALL_FEATURE_COLUMNS,
            "E2_No_Lags": [c for c in ALL_FEATURE_COLUMNS if not c.startswith("demand_lag_")],
            "E3_No_Rolling_Stats": [c for c in ALL_FEATURE_COLUMNS if not (c.startswith("rolling_mean_") or c.startswith("rolling_sum_") or c.startswith("rolling_std_"))],
            "E4_No_Calendar": [c for c in ALL_FEATURE_COLUMNS if c not in ["day_of_week", "day_of_month", "month", "quarter", "is_weekend", "day_of_week_sin", "day_of_week_cos", "month_sin", "month_cos"]],
            "E5_No_Promotions": [c for c in ALL_FEATURE_COLUMNS if not c.startswith("promotion_")],
            "E6_No_Pricing": [c for c in ALL_FEATURE_COLUMNS if c not in ["base_price", "cost_price"]],
            "E7_No_Inventory": [c for c in ALL_FEATURE_COLUMNS if not c.startswith("prev_day_")],
            "E8_No_Metadata": [c for c in ALL_FEATURE_COLUMNS if c not in ["product_id", "category_id", "popularity_class", "demand_pattern_class"]]
        }

        ablation_rows = []
        baseline_mae = None

        for exp_id, cols in ablation_defs.items():
            # Build custom column transformer pipeline for specific column subset
            cat_cols = [c for c in CATEGORICAL_FEATURES if c in cols]
            num_cols = [c for c in NUMERICAL_FEATURES if c in cols]
            
            from sklearn.compose import ColumnTransformer
            from sklearn.preprocessing import OneHotEncoder
            from sklearn.pipeline import Pipeline
            from sklearn.ensemble import HistGradientBoostingRegressor
            from ml.forecasting.classical_models import NonNegativeRegressorWrapper

            transformers = []
            if cat_cols:
                transformers.append(("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat_cols))
            if num_cols:
                transformers.append(("num", "passthrough", num_cols))

            preprocessor = ColumnTransformer(transformers=transformers)
            hgb = HistGradientBoostingRegressor(max_iter=150, max_depth=8, learning_rate=0.05, random_state=42)
            pipe = Pipeline([("prep", preprocessor), ("reg", NonNegativeRegressorWrapper(hgb))])

            pipe.fit(X_tr.loc[uncens_tr, cols], y_tr[uncens_tr])
            preds = pipe.predict(X_va.loc[:, cols])

            metrics = calculate_metrics(y_va[uncens_va], preds[uncens_va])
            mae = metrics["mae"]
            if exp_id == "E1_Full_Features":
                baseline_mae = mae

            delta_pct = round(((mae - baseline_mae) / baseline_mae) * 100, 2) if baseline_mae else 0.0

            ablation_rows.append({
                "experiment_id": exp_id,
                "features_retained_count": len(cols),
                "features_removed_count": len(ALL_FEATURE_COLUMNS) - len(cols),
                "val_mae": mae,
                "val_rmse": metrics["rmse"],
                "val_wape": metrics["wape"],
                "mae_delta_pct_vs_e1": delta_pct
            })

        df_ablation = pd.DataFrame(ablation_rows)
        df_ablation.to_csv(self.experiments_dir / "ablation_results.csv", index=False)

        # Plot Ablation Comparison Chart
        fig, ax = plt.subplots(figsize=(10, 5))
        bars = ax.barh(df_ablation["experiment_id"], df_ablation["val_mae"], color="#1f77b4", alpha=0.8)
        ax.axvline(baseline_mae, color="red", linestyle="--", lw=1.5, label=f"E1 Baseline MAE: {baseline_mae:.2f}")
        ax.set_title("Feature Ablation Impact on Validation MAE (HistGradientBoosting)", fontsize=13, fontweight="bold", pad=12)
        ax.set_xlabel("Validation Mean Absolute Error (MAE)", fontsize=11)
        ax.invert_yaxis()
        ax.legend(frameon=True)

        for bar in bars:
            w = bar.get_width()
            ax.text(w + 0.02, bar.get_y() + bar.get_height() / 2, f"{w:.2f}", va="center", fontsize=9)

        plt.tight_layout()
        plt.savefig(self.plots_dir / "ablation_comparison.png", dpi=300)
        plt.close(fig)

        print(f"Phase 4.2 Complete: 8 ablation runs executed. Output saved to {self.experiments_dir / 'ablation_results.csv'}")
        return df_ablation

    # =========================================================================
    # PHASE 5: Model Evaluation & Explainability
    # =========================================================================
    def run_phase_5_evaluation_and_explainability(self):
        print("\n--- Running Phase 5: Multi-Metric Evaluation & Feature Explainability ---")
        # 1. Refit final model on Train + Val
        df_train_val = pd.concat([self.df_train, self.df_val], ignore_index=True)
        X_tr_val, y_tr_val, cens_tr_val, _ = extract_xy_and_censoring_mask(df_train_val)
        X_te, y_te, cens_te, id_te = extract_xy_and_censoring_mask(self.df_test)
        uncens_tr_val = ~cens_tr_val

        final_pipe = build_hist_gradient_boosting_pipeline(max_iter=150, max_depth=8, learning_rate=0.05, random_state=42)
        final_pipe.fit(X_tr_val[uncens_tr_val], y_tr_val[uncens_tr_val])

        # Test predictions
        preds_te = final_pipe.predict(X_te)
        uncens_te = ~cens_te

        # Comprehensive regression metrics
        y_true_uncens = y_te[uncens_te].to_numpy(dtype=float)
        y_pred_uncens = preds_te[uncens_te]

        mae = float(np.mean(np.abs(y_true_uncens - y_pred_uncens)))
        rmse = float(np.sqrt(np.mean((y_true_uncens - y_pred_uncens) ** 2)))
        wape = float(np.sum(np.abs(y_true_uncens - y_pred_uncens)) / np.sum(y_true_uncens))
        mbe = float(np.mean(y_pred_uncens - y_true_uncens))
        smape = float(np.mean(2.0 * np.abs(y_pred_uncens - y_true_uncens) / (np.abs(y_true_uncens) + np.abs(y_pred_uncens) + 1e-6))) * 100

        test_metrics = {
            "test_uncensored_mae": round(mae, 4),
            "test_uncensored_rmse": round(rmse, 4),
            "test_uncensored_wape": round(wape, 4),
            "test_uncensored_mbe_bias": round(mbe, 4),
            "test_uncensored_smape_pct": round(smape, 2),
            "test_sample_count": int(np.sum(uncens_te)),
            "censored_stockout_count": int(np.sum(cens_te))
        }

        # 2. Prediction Errors & Segmented Error Analysis
        df_errors = id_te.copy()
        df_errors["actual_demand"] = y_te.to_numpy(dtype=float)
        df_errors["predicted_demand"] = np.round(preds_te, 2)
        df_errors["residual"] = df_errors["predicted_demand"] - df_errors["actual_demand"]
        df_errors["absolute_error"] = np.abs(df_errors["residual"])
        df_errors["is_censored"] = cens_te.to_numpy(dtype=bool)

        # Merge category and price
        prod_meta = self.df_all[["product_id", "category_name", "popularity_class", "base_price"]].drop_duplicates()
        df_errors = df_errors.merge(prod_meta, on="product_id", how="left")
        df_errors.to_csv(self.metrics_dir / "prediction_errors.csv", index=False)

        # Error analysis breakdown
        median_vol = df_errors["actual_demand"].median()
        analysis_breakdown = {
            "high_demand_products_mae": round(float(df_errors[df_errors["actual_demand"] >= median_vol]["absolute_error"].mean()), 4),
            "low_demand_products_mae": round(float(df_errors[df_errors["actual_demand"] < median_vol]["absolute_error"].mean()), 4),
            "stockout_periods_mae": round(float(df_errors[df_errors["is_censored"]]["absolute_error"].mean()), 4) if df_errors["is_censored"].any() else "no_stockouts_in_test",
            "non_stockout_mae": round(float(df_errors[~df_errors["is_censored"]]["absolute_error"].mean()), 4)
        }
        test_metrics["error_analysis"] = analysis_breakdown

        with open(self.metrics_dir / "test_metrics.json", "w", encoding="utf-8") as f:
            json.dump(test_metrics, f, indent=2)

        # 3. Permutation Feature Importance on Validation Set
        print("Calculating Permutation Feature Importance on Validation Data...")
        X_va, y_va, cens_va, _ = extract_xy_and_censoring_mask(self.df_val)
        uncens_va = ~cens_va
        
        # Fit model on train
        p_val = build_hist_gradient_boosting_pipeline(max_iter=150, max_depth=8, learning_rate=0.05, random_state=42)
        X_tr, y_tr, cens_tr, _ = extract_xy_and_censoring_mask(self.df_train)
        p_val.fit(X_tr[~cens_tr], y_tr[~cens_tr])

        perm = permutation_importance(
            p_val, X_va[uncens_va], y_va[uncens_va],
            scoring="neg_mean_absolute_error", n_repeats=5, random_state=42, n_jobs=-1
        )
        importances = pd.DataFrame({
            "feature": ALL_FEATURE_COLUMNS,
            "importance_mean_mae_drop": np.round(perm.importances_mean, 4),
            "importance_std": np.round(perm.importances_std, 4)
        }).sort_values("importance_mean_mae_drop", ascending=False).reset_index(drop=True)

        importances.to_csv(self.metrics_dir / "feature_importance.csv", index=False)

        # 4. Generate All 7 Publication Plots
        self._generate_phase_5_plots(df_errors, importances)
        print("Phase 5 Complete: All metrics, error breakdowns, and 7 plots generated.")

    def _generate_phase_5_plots(self, df_errors: pd.DataFrame, importances: pd.DataFrame):
        uncens = df_errors[~df_errors["is_censored"]]
        
        # Plot 1: Actual vs Predicted
        fig, ax = plt.subplots(figsize=(8, 6))
        ax.scatter(uncens["actual_demand"], uncens["predicted_demand"], alpha=0.5, color="#1f77b4", edgecolors="none")
        max_val = max(uncens["actual_demand"].max(), uncens["predicted_demand"].max())
        ax.plot([0, max_val], [0, max_val], color="red", linestyle="--", lw=2, label="Perfect Forecast (y = x)")
        ax.set_title("1. Actual vs Predicted Daily Demand (Held-out Test Period)", fontsize=13, fontweight="bold", pad=12)
        ax.set_xlabel("Actual Demand (Units)", fontsize=11)
        ax.set_ylabel("Predicted Demand (Units)", fontsize=11)
        ax.legend()
        plt.tight_layout()
        plt.savefig(self.plots_dir / "1_actual_vs_predicted.png", dpi=300)
        plt.close(fig)

        # Plot 2: Residual distribution
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.hist(uncens["residual"], bins=30, color="#2ca02c", alpha=0.7, edgecolor="white")
        ax.axvline(0, color="black", linestyle="--", lw=1.5)
        ax.set_title("2. Residual Distribution (Predicted - Actual)", fontsize=13, fontweight="bold", pad=12)
        ax.set_xlabel("Residual Demand Units", fontsize=11)
        ax.set_ylabel("Frequency", fontsize=11)
        plt.tight_layout()
        plt.savefig(self.plots_dir / "2_residual_distribution_histogram.png", dpi=300)
        plt.close(fig)

        # Plot 3: Residual vs Predicted
        fig, ax = plt.subplots(figsize=(8, 5.5))
        ax.scatter(uncens["predicted_demand"], uncens["residual"], alpha=0.5, color="#ff7f0e", edgecolors="none")
        ax.axhline(0, color="black", linestyle="--", lw=1.5)
        ax.set_title("3. Residual vs Predicted Demand (Homoscedasticity Check)", fontsize=13, fontweight="bold", pad=12)
        ax.set_xlabel("Predicted Demand Units", fontsize=11)
        ax.set_ylabel("Residual (Predicted - Actual)", fontsize=11)
        plt.tight_layout()
        plt.savefig(self.plots_dir / "3_residual_vs_predicted_scatter.png", dpi=300)
        plt.close(fig)

        # Plot 4: Model comparison benchmark
        comp_path = self.metrics_dir / "model_comparison.csv"
        if comp_path.exists():
            df_comp = pd.read_csv(comp_path).sort_values("cv_mae_mean", ascending=True)
            fig, ax = plt.subplots(figsize=(9, 5))
            ax.barh(df_comp["model_name"], df_comp["cv_mae_mean"], xerr=df_comp["cv_mae_std"], color="#4C72B0", alpha=0.85, capsize=4)
            ax.set_title("4. Cross-Validation MAE Comparison across Baseline & Classical Models", fontsize=12, fontweight="bold", pad=12)
            ax.set_xlabel("Mean Absolute Error (CV Mean ± Std)", fontsize=11)
            ax.invert_yaxis()
            plt.tight_layout()
            plt.savefig(self.plots_dir / "4_model_comparison_benchmark.png", dpi=300)
            plt.close(fig)

        # Plot 5: Product-level forecast error
        fig, ax = plt.subplots(figsize=(11, 5))
        p_err = uncens.groupby("product_id")["absolute_error"].mean().reset_index().sort_values("absolute_error", ascending=False)
        ax.bar(p_err["product_id"], p_err["absolute_error"], color="#C44E52", alpha=0.85)
        ax.set_title("5. Product-Level Forecast Error (Mean Absolute Error on Test Set)", fontsize=12, fontweight="bold", pad=12)
        ax.set_xlabel("Product ID", fontsize=11)
        ax.set_ylabel("MAE (Units)", fontsize=11)
        plt.xticks(rotation=45)
        plt.tight_layout()
        plt.savefig(self.plots_dir / "5_product_level_forecast_error.png", dpi=300)
        plt.close(fig)

        # Plot 6: Category-level performance
        fig, ax = plt.subplots(figsize=(9, 5))
        c_err = uncens.groupby("category_name")["absolute_error"].mean().reset_index().sort_values("absolute_error", ascending=False)
        ax.bar(c_err["category_name"], c_err["absolute_error"], color="#55A868", alpha=0.85)
        ax.set_title("6. Category-Level Forecast MAE", fontsize=12, fontweight="bold", pad=12)
        ax.set_xlabel("Category", fontsize=11)
        ax.set_ylabel("MAE (Units)", fontsize=11)
        plt.xticks(rotation=15)
        plt.tight_layout()
        plt.savefig(self.plots_dir / "6_category_level_performance.png", dpi=300)
        plt.close(fig)

        # Plot 7: Top 15 Feature Importances
        fig, ax = plt.subplots(figsize=(9, 6))
        top15 = importances.head(15).iloc[::-1]
        ax.barh(top15["feature"], top15["importance_mean_mae_drop"], xerr=top15["importance_std"], color="#8172B3", alpha=0.85, capsize=3)
        ax.set_title("7. Top 15 Features by Permutation Importance (MAE Degradation)", fontsize=12, fontweight="bold", pad=12)
        ax.set_xlabel("Mean MAE Increase when Feature is Shuffled", fontsize=11)
        plt.tight_layout()
        plt.savefig(self.plots_dir / "7_feature_importance_top15.png", dpi=300)
        plt.close(fig)


def run_all_experiments():
    orch = MLOrchestrator()
    orch.run_phase_3_cv_and_comparison()
    orch.run_phase_4_hyperparameter_tuning()
    orch.run_phase_4_ablation_experiments()
    orch.run_phase_5_evaluation_and_explainability()
    print("\nALL PHASES 3, 4, AND 5 EXECUTED SUCCESSFULLY!")


if __name__ == "__main__":
    run_all_experiments()
