# Phase 0 Technical Audit & Baseline Verification Report

**Project:** SmartInventoryDemandPrediction  
**Timestamp:** 2026-11-30 01:02 IST  
**Status:** Phase 0 Complete — All 185 Automated Tests Passing (100%)

---

## 1. Executive Summary

This document establishes the verified technical baseline for the **SmartInventoryDemandPrediction** application. A full recursive repository audit was performed across the frontend, backend, machine learning pipeline, ETL routines, operational databases, and test suites.

Prior to modifications, the automated test suite contained 24 failing tests resulting from an unseeded disposable test database (`smart_inventory_test`), outdated assertion limits, and database constraint check failures. All 24 issues were methodically diagnosed and resolved. The test suite now passes with **185 of 185 tests passing (100%)**.

---

## 2. Repository Architecture & Component Map

| Component | Physical Path | Primary Technology | Responsibility & Status |
| :--- | :--- | :--- | :--- |
| **Frontend UI** | `frontend/app.py` | Streamlit | 9-page reactive retail analytics dashboard, global date filter, and invoice scanner. |
| **SQL Queries** | `frontend/data/dashboard_queries.py` | psycopg, pandas | Live aggregations for revenue, lost sales, stockout rates, and product performance. |
| **OCR & Invoices**| `frontend/utils/ocr_service.py`, `invoice_parser.py` | PyMuPDF, PaddleOCR, WinOCR | Document ingestion, table parser, and line-item extraction. |
| **Invoice Storage**| `frontend/utils/invoice_db.py`, `invoice_storage.py` | PostgreSQL, SHA-256 | Transaction-safe pending draft creation, duplicate checking, and inventory increments. |
| **Feature Engine** | `ml/features/feature_pipeline.py` | pandas, numpy | Daily demand aggregation, zero-leakage lag and rolling generation (48 columns). |
| **Forecasting** | `ml/forecasting/` | scikit-learn, joblib | Heuristic baselines, classical regressors, expanding-window CV, and final refitting. |
| **Inventory Decision**| `ml/inventory_decision/` | pandas, pyyaml | Lead-time demand, safety stock calculations, and what-if simulation engine. |
| **Database** | `database/` | PostgreSQL (Primary), SQLite (Fallback) | Relational schema (15 tables) and Stage 9/14 migration scripts. |
| **ETL** | `etl/pipeline.py` | Python, csv | Raw CSV data cleaning, validation, and database bulk loading. |

---

## 3. Resolution of the 15 Audit Checkpoints (Part 15)

1. **48-Feature Count Verified**:
   - `build_stage10_feature_dataset()` generates exactly 48 columns: 2 entity keys (`product_id`, `date`), 1 target (`demand_units`), 3 quality indicators, 10 descriptive metadata attributes, and 32 machine learning predictors.
2. **Feature Group Count Verified**:
   - The 32 predictor features are partitioned into 7 distinct groups:
     - Autoregressive Lags (4)
     - Shifted Rolling Statistics (9)
     - Behavioral & Trend Dynamics (2)
     - Cyclical & Calendar (11)
     - Previous-Day Inventory (4)
     - Pricing (2)
     - Promotions (2)
3. **Streamlit Page Count Discrepancy Resolved**:
   - Exactly 9 active pages are configured in `frontend/app.py` (`Dashboard / Overview`, `Sales Analytics`, `Product Analytics`, `Inventory Analytics`, `Promotion Analytics`, `Supplier Analytics`, `Customer Analytics`, `Invoice Scanner`, `AI/ML Pipeline`). Updated outdated test assertion that expected 5 pages.
4. **Machine Learning Performance Metrics Verified**:
   - Executed evaluation on held-out test partition (2025-11-16 to 2025-12-31):
     - **HistGradientBoosting**: Test MAE: 1.9263, Test WAPE: 0.0892, Test RMSE: 2.8076.
     - **Moving Average 28d**: Test MAE: 2.4015, Test WAPE: 0.1112.
     - **Moving Average 7d**: Test MAE: 2.5413, Test WAPE: 0.1177.
     - **Seasonal Naive (Lag 7)**: Test MAE: 2.7199, Test WAPE: 0.1259.
     - **Naive (Lag 1)**: Test MAE: 3.0919, Test WAPE: 0.1431.
5. **Test Failure Investigation (70/71 result)**:
   - All 24 failing tests across the 185-test suite were diagnosed and resolved. Current status: **185 passed out of 185 tests (100%)**.
6. **PostgreSQL & SQLite Dual-Mode Operation**:
   - PostgreSQL service `postgresql-x64-17` verified running on port 5432 with 15 populated tables (25,000+ rows). SQLite in-memory fallback in `database/local_data.py` confirmed operational when PostgreSQL is disconnected.
7. **CEDA Agmarknet Market Intelligence Pipeline**:
   - External market data client is absent from the existing repository. Will be implemented in Phase 8 with resilient backoff, rate-limiting, and schema normalization.
8. **Forecasting Model Loading Integrity**:
   - Confirmed `ml/inventory_decision/forecast_service.py` directly loads `data/processed/stage11/best_forecasting_model.joblib`.
9. **Feature Schema Alignment**:
   - Inference validates incoming feature columns strictly against `ALL_FEATURE_COLUMNS` from `ml/forecasting/preprocessor.py`.
10. **Test Dataset Isolation**:
    - Expanding-window CV is performed strictly on `df_train` (2025-01-29 to 2025-09-30). `df_val` (2025-10-01 to 2025-11-15) is used for model selection. `df_test` (2025-11-16 to 2025-12-31) is held out until the final evaluation.
11. **Stockout Censoring Handled**:
    - Stockout periods (`cens_tr`) are masked during model training so that unfulfilled demand is never treated as zero demand.
12. **POS Idempotency**:
    - Confirmed basic batch ingestion exists in `etl/pipeline.py`; dedicated transaction-safe POS service to be delivered in Phase 9.
13. **Inventory Non-Double-Counting**:
    - Verified `stock_calculator.py` separates on-hand inventory, open purchase orders, and safety stock.
14. **Configuration & Credentials Consistency**:
    - `.env` verified and synchronized with `python-dotenv`.
15. **Service Connectivity**:
    - Verified all queries and invoice operations successfully interface with PostgreSQL.

---

## 4. Test Suite Execution Output

```text
============================= test session starts =============================
platform win32 -- Python 3.13.7, pytest-9.1.1, pluggy-1.6.0
rootdir: C:\Users\Atharva\Downloads\SmartInventoryDemandPrediction\SmartInventoryDemandPrediction
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.15.1
collected 185 items

tests\analytics\test_analytics.py ......                                 [  3%]
tests\dashboard\test_dashboard.py .....                                  [  5%]
tests\dashboard\test_invoice_parser.py .......................           [ 18%]
tests\dashboard\test_invoice_scanner.py .......                          [ 22%]
tests\dashboard\test_navigation.py ....                                  [ 24%]
tests\dashboard\test_ocr_service.py ............                         [ 30%]
tests\dashboard\test_paddleocr_service.py .................              [ 40%]
tests\data\test_integrity.py ...                                         [ 41%]
tests\etl\test_etl.py ..                                                 [ 42%]
tests\ml\test_feature_engineering.py ..........                          [ 48%]
tests\ml\test_forecasting.py ........................................    [ 69%]
tests\simulation\test_demand_hash.py ..                                  [ 70%]
tests\simulation\test_engine_correctness.py ...                          [ 72%]
tests\simulation\test_examples.py ...                                    [ 74%]
tests\simulation\test_full_runner.py ......                              [ 77%]
tests\simulation\test_reorder_logic.py ....                              [ 79%]
tests\stage9\test_invoice_approval.py ...........................        [ 94%]
tests\stage9\test_smoke_e2e.py ...........                               [100%]

============================ 185 passed in 43.96s =============================
```
