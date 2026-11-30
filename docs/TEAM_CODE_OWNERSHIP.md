# SmartInventoryDemandPrediction — Four-Member Technical Ownership Guide

This document defines the technical ownership, exact source code files, expected viva questions, and practical examination demonstration responsibilities for each member of the four-person team.

---

## 1. What Every Team Member Must Know (Shared Foundation)

Regardless of individual assignment, every student must be able to explain these 10 core concepts:
1. **Core Problem:** Solving stockout lost sales and overstock holding costs in an electronics retail business.
2. **Architecture:** Streamlit frontend directly communicating with Python backend services and PostgreSQL (with SQLite offline fallback). *No React or FastAPI is used.*
3. **Dataset Provenance:** The core 20-SKU retail dataset is an internally generated synthetic dataset (`seed=42`, `data_generator/__main__.py`). *It is not from Kaggle.*
4. **CEDA Agmarknet:** An external macroeconomic market data demo (Phase 8) tracking wholesale mandi prices, housed in the Operations expander.
5. **Main ML Problem:** Supervised time-series regression predicting next-day demand ($\hat{y}_{t+1}$) per product.
6. **Zero-Leakage Guarantee:** Lags and rolling stats shift target demand by 1 day (`shift(1)`), preventing future look-ahead leakage.
7. **Best Model:** `HistGradientBoostingRegressor` won with Test MAE **1.95 units** and WAPE **9.11%**.
8. **Inventory Formula:** Reorder Point $ROP = (d \times L) + SS$, where Safety Stock $SS = Z_{\alpha}\sqrt{L\sigma_d^2 + d^2\sigma_L^2}$.
9. **Security Model:** PBKDF2-HMAC-SHA256 password hashing (100,000 rounds) and backend-enforced RBAC (`@require_permission`).
10. **Application Startup:** `.\run_local.ps1` starts Streamlit on port `5173`.

---

## 2. Member 1: Data Engineering & Database Architecture

### 2.1 Ownership Scope
- Synthetic retail environment simulation and generation.
- Relational PostgreSQL database schema, migrations, constraints, and indexes.
- Thread-safe connection pooling and SQLite/CSV offline fallback.
- POS data ingestion, idempotency, and sales reconciliation.

### 2.2 Exact Files to Master
- [data_generator/__main__.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/data_generator/__main__.py) & [simulation.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/data_generator/simulation.py): Data generation CLI and daily retail loop.
- [database/schema/schema.sql](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/database/schema/schema.sql): Relational DDL definitions and foreign key constraints.
- [database/pool.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/database/pool.py): Connection pool using `queue.LifoQueue` and `threading.Lock`.
- [backend/services/pos_ingestion_service.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/backend/services/pos_ingestion_service.py): POS batch ingestion, barcode resolution, and row locking.
- [database/local_data.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/database/local_data.py): Offline SQLite fallback engine.

### 2.3 Key Functions to Explain in Viva
- `ConnectionPool.checkout()` & `checkin()` in `database/pool.py`.
- `POSIngestionService.ingest_csv()`: Explaining SHA-256 batch hash deduplication and `SELECT ... FOR UPDATE` alphabetical row locking.
- `POSIngestionService.reconcile_sales()`: Proving reconciliation between physical stock movement logs and financial sales rows.

### 2.4 Live Practical Demonstration Duty
- Demonstrate the **Database Telemetry & Operations Center** in the dashboard.
- Show active connection pool stats, database size, and latency.
- Ingest a batch POS CSV and prove duplicate batch re-submission is cleanly skipped.

---

## 3. Member 2: Machine Learning & Demand Forecasting

### 3.1 Ownership Scope
- Exploratory data analysis (EDA) and autocorrelation analysis.
- 48-feature store engineering and zero-leakage invariant verification.
- Temporal cross-validation, hyperparameter tuning, and ablation studies.
- Model training, evaluation metrics (MAE, WAPE, RMSE, MBE), and model registry.

### 3.2 Exact Files to Master
- [ml/features/feature_pipeline.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/ml/features/feature_pipeline.py): 48-feature engineering engine.
- [ml/features/data_extractor.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/ml/features/data_extractor.py): Continuous Cartesian calendar grid extractor.
- [ml/forecasting/model_trainer.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/ml/forecasting/model_trainer.py): HistGradientBoosting training and evaluation logic.
- [ml/experiments/experiment_runner.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/ml/experiments/experiment_runner.py): 5-Fold expanding window CV and ablation runner.
- [ml/registry/model_registry.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/ml/registry/model_registry.py): Artifact registration and SHA-256 hash validation.
- [ml/monitoring/drift_monitor.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/ml/monitoring/drift_monitor.py): Kolmogorov-Smirnov and PSI drift detection.

### 3.3 Key Functions to Explain in Viva
- `FeaturePipeline.build_feature_matrix()`: Explain why `shift(1)` is applied before rolling stats.
- `ExperimentRunner.run_expanding_window_cv()`: Explain why standard random K-fold violates temporal order.
- `DriftMonitor.calculate_psi()`: Explain the Population Stability Index formula and decile binning.

### 3.4 Live Practical Demonstration Duty
- Walk through **AI/ML Pipeline** Tabs 1 through 10.
- Point out the 8-stage Feature Ablation table (proving lag demand is the dominant predictive driver).
- Demonstrate model explainability (top permutation feature importance horizontal bar chart).

---

## 4. Member 3: Frontend, Visualizations & Inventory Decision Support

### 4.1 Ownership Scope
- Streamlit application structure, sidebar routing, and page layouts.
- Plotly interactive visualization library ([frontend/utils/ui_charts.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/frontend/utils/ui_charts.py)).
- Inventory replenishment recommendation engine ($ROP, SS$).
- 30-day Monte Carlo multi-scenario replenishment simulation.
- Business analytics pages: Sales, Product Price Elasticity, Promotion Lift, Supplier OTIF.

### 4.2 Exact Files to Master
- [frontend/app.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/frontend/app.py): Main dashboard entry point and navigation.
- [frontend/utils/ui_charts.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/frontend/utils/ui_charts.py): 15 modular Plotly visualizers.
- [ml/inventory_decision/replenishment_service.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/ml/inventory_decision/replenishment_service.py): Reorder point and safety stock calculators.
- [ml/inventory_decision/simulation/engine.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/ml/inventory_decision/simulation/engine.py): Monte Carlo policy simulator.
- [frontend/data/dashboard_queries.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/frontend/data/dashboard_queries.py): Direct SQL analytical queries.

### 4.3 Key Functions to Explain in Viva
- `ReplenishmentService.calculate_reorder_parameters()`: Lead-time demand + safety stock formula under stochastic lead times.
- `ui_charts.plot_price_vs_demand()`: Bubble scatter plot mapping price elasticity ($E_d$).
- `ui_charts.plot_stock_vs_reorder()`: Dynamic threshold coloring (Red = Stock $\le ROP$).

### 4.4 Live Practical Demonstration Duty
- Walk through **Dashboard / Overview**, **Product Analytics** (Price Elasticity), and **Inventory Analytics**.
- Show the interactive Reorder Point bar chart and point out products flagged in Red.
- Run a live Next-Day Demand Forecast in AI/ML Pipeline Tab 11 showing the 95% confidence intervals.

---

## 5. Member 4: Security, Document AI, Testing & Deployment

### 5.1 Ownership Scope
- Authentication, PBKDF2-HMAC-SHA256 password hashing, and session management.
- Role-Based Access Control (RBAC) permission enforcement guards.
- Multi-tier OCR engine routing and transactional invoice approval.
- External CEDA Agmarknet API integration and rate limiting.
- Automated testing suite (222 tests) and Docker containerization.

### 5.2 Exact Files to Master
- [backend/security/auth_service.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/backend/security/auth_service.py): Cryptographic password hashing and session tokens.
- [backend/security/rbac.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/backend/security/rbac.py): Granular permission matrix and `@require_permission` decorator.
- [frontend/utils/ocr_service.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/frontend/utils/ocr_service.py) & [invoice_db.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/frontend/utils/invoice_db.py): Multi-engine OCR extraction and atomic stock receipt.
- [backend/services/ceda_client.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/backend/services/ceda_client.py): CEDA API client with exponential backoff and jitter.
- [docker-compose.yml](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/docker-compose.yml) & [Dockerfile](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/Dockerfile): Multi-container orchestration.

### 5.3 Key Functions to Explain in Viva
- `auth_service.hash_password()` & `verify_password()`: Explaining constant-time comparison.
- `rbac.require_permission()`: Explaining how backend service boundaries reject unauthorized callers.
- `invoice_db.approve_invoice_and_update_stock()`: Explaining daily same-day UPSERT logic preserving `opening_stock`.
- `ceda_client.fetch_market_prices()`: Explaining HTTP 429 rate-limit backoff and offline baseline fallback.

### 5.4 Live Practical Demonstration Duty
- Demonstrate the **Invoice Scanner** page: upload an invoice, inspect parsed items, and commit approved stock.
- Switch roles in the sidebar (Admin vs Cashier vs Analyst) to demonstrate dynamic RBAC gating.
- Run `pytest tests/` in the terminal to prove all 222 automated tests pass with 100% success.
