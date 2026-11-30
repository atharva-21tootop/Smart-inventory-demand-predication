# SmartInventoryDemandPrediction — Important Files & Repository Code Map

## 1. Master Repository File Map

| File Path | Functional Subsystem | Primary Responsibility | Key Classes / Functions | Importance Level |
| :--- | :--- | :--- | :--- | :---: |
| **`frontend/app.py`** | Presentation | Main Streamlit web application & 9-page navigation router | `main()`, `render_dashboard()`, `t1..t12` tabs | **CRITICAL** |
| **`frontend/utils/ui_charts.py`** | Presentation | Modular Plotly interactive visualization library | `plot_sales_trend()`, `plot_stock_vs_reorder()` | **CRITICAL** |
| **`frontend/data/dashboard_queries.py`** | Data Access | Database read queries with automated SQLite/CSV fallback | `run_query()`, `get_overall_metrics()`, `get_sales_trend()` | **CRITICAL** |
| **`database/pool.py`** | Database Core | Thread-safe connection pooling for PostgreSQL | `ConnectionPool`, `get_global_pool()` | **CRITICAL** |
| **`database/db_connection.py`** | Database Core | Central connection dispatcher and pool consumer | `get_connection()` | **CRITICAL** |
| **`ml/features/feature_pipeline.py`** | ML Feature Store | 48-feature zero-leakage calendar grid generator | `FeaturePipeline.build_feature_matrix()` | **CRITICAL** |
| **`ml/features/data_extractor.py`** | ML Feature Store | Continuous 365-day Cartesian grid SQL extractor | `DataExtractor.extract_training_grid()` | **CRITICAL** |
| **`ml/forecasting/model_trainer.py`** | ML Training | Model trainer with temporal expanding-window validation | `ModelTrainer.train_and_evaluate()` | **CRITICAL** |
| **`ml/inventory_decision/replenishment_service.py`**| Decision Support| Statistical Reorder Point ($ROP$) & Safety Stock ($SS$) | `ReplenishmentService.generate_recommendations()` | **CRITICAL** |
| **`ml/inventory_decision/simulation/engine.py`** | Decision Support| 30-Day Monte Carlo replenishment policy simulation | `SimulationEngine.run_simulation()` | **CRITICAL** |
| **`ml/registry/model_registry.py`** | MLOps Core | SHA-256 verified model registration and atomic deployment | `ModelRegistry.register_model()`, `load_active_model()`| **CRITICAL** |
| **`backend/services/pos_ingestion_service.py`**| Operational Core | Idempotent POS batch ingestion with row locks | `POSIngestionService.ingest_csv()`, `reconcile_sales()`| **CRITICAL** |
| **`backend/security/auth_service.py`** | Security | PBKDF2-HMAC-SHA256 password hashing & 256-bit sessions | `hash_password()`, `verify_password()`, `create_session()`| **CRITICAL** |
| **`backend/security/rbac.py`** | Security | Role-Based Access Control matrix & permission guards | `has_permission()`, `ROLE_PERMISSIONS` | **CRITICAL** |
| **`frontend/utils/ocr_service.py`** | Document AI | Multi-tier OCR engine router (WinOCR, Tesseract, Paddle) | `perform_ocr()`, `get_available_engines()` | **IMPORTANT** |
| **`frontend/utils/invoice_db.py`** | Document AI | Transactional invoice stock commit with row locks | `approve_invoice_and_update_stock()` | **IMPORTANT** |
| **`backend/services/ceda_client.py`** | Integration | Resilient CEDA Agmarknet wholesale API client | `CEDAClient.fetch_market_prices()` | **IMPORTANT** |
| **`backend/services/market_intelligence_service.py`**| Integration | Commodity price tracking & volatility analytics | `MarketIntelligenceService.sync_market_data()` | **IMPORTANT** |
| **`database/backup_service.py`** | Database Ops | Cryptographic SQL dump backup and restore engine | `BackupService.create_backup()`, `restore_backup()` | **IMPORTANT** |
| **`database/health.py`** | Database Ops | Live connection latency, database size, and cache telemetry| `check_database_health()` | **IMPORTANT** |
| **`ml/monitoring/drift_monitor.py`** | MLOps | KS two-sample test and Population Stability Index (PSI) | `DriftMonitor.evaluate_covariate_drift()` | **IMPORTANT** |
| **`ml/experiments/experiment_runner.py`** | ML Research | 5-Fold temporal CV and 8-stage feature ablation runner | `ExperimentRunner.run_ablation_study()` | **IMPORTANT** |
| **`data_generator/__main__.py`** | Data Engineering| CLI stochastic retail environment generator | `main()` | **SUPPORTING** |
| **`data_generator/simulation.py`** | Data Engineering| Daily customer purchasing & stockout simulation | `run_simulation()` | **SUPPORTING** |
| **`etl/pipeline.py`** | Data Engineering| Raw CSV to PostgreSQL schema ingestion ETL | `ETLPipeline.run()` | **SUPPORTING** |
| **`database/local_data.py`** | Database Ops | Bundled CSV fallback engine when PostgreSQL is offline | `load_local_tables()`, `_run_local_query()` | **SUPPORTING** |
| **`scripts/health_check.py`** | Verification | Standalone comprehensive production diagnostic script | `run_health_check()` | **SUPPORTING** |

---

## 2. In-Depth Analysis of Critical Source Files

### 2.1 `frontend/app.py`
- **Why It Exists:** Serves as the central user interface, entry point, and execution orchestrator for the entire application.
- **Problem It Solves:** Replaces disjointed command-line scripts with an enterprise visual dashboard providing 9 cohesive analytical and operational workflows.
- **What It Imports:** Streamlit (`st`), Pandas (`pd`), `importlib`, `frontend.utils.ui_charts`, `frontend.data.dashboard_queries`, `backend.security.rbac`, `backend.services.*`.
- **What Calls It:** Initiated directly by Streamlit via `streamlit run frontend/app.py` or `.\run_local.ps1`.
- **Key Functions / Blocks:**
  - `active_role`: Captures active RBAC persona from the sidebar and binds to `st.session_state["auth_role"]`.
  - Lines 120–220: `Dashboard / Overview` page rendering KPIs and sales trends.
  - Lines 330–380: `Inventory Analytics` rendering stock vs reorder point bar charts and Monte Carlo simulation comparisons.
  - Lines 950–1400: `AI/ML Pipeline` rendering 12 academic evaluation tabs.
- **Database Interactions:** Calls `dashboard_queries.py` and `database/pool.py` for read-only aggregations and invokes `invoice_db.py` / `pos_ingestion_service.py` for transactional writes.
- **Consequence of Removal / Failure:** The entire web presentation layer is eliminated; users cannot visualize data or interact with models.

---

### 2.2 `frontend/utils/ui_charts.py`
- **Why It Exists:** Centralizes all Plotly visual chart generation into reusable, theme-consistent, and schema-resilient functions.
- **Problem It Solves:** Prevents chart duplication, eliminates Vega-Lite discrete zoom warnings, formats hover tooltips with units, and safely handles missing or renamed DataFrame columns.
- **What It Imports:** `pandas`, `numpy`, `plotly.express`, `plotly.graph_objects`.
- **What Calls It:** Imported and called across all 9 pages of `frontend/app.py`.
- **Key Functions:**
  - `plot_sales_trend(trend_df)`: Daily volume bars with 7-day rolling moving average line overlay.
  - `plot_stock_vs_reorder(recom_df, limit)`: Horizontal stock bars highlighted in Red if current stock $\le ROP$.
  - `plot_model_comparison_benchmark(comp_df)`: Grouped bar chart comparing MAE and WAPE across candidate algorithms.
  - `plot_actual_vs_predicted_scatter(errors_df)`: Scatterplot with a 45-degree ideal parity line ($y = x$).
  - `plot_forecast_with_uncertainty(hist_series, forecast_qty, date)`: Historical trajectory extending into next-day prediction with $\pm 1.96 \cdot \text{RMSE}$ error bars.
- **Consequence of Removal / Failure:** All visual charts fail; pages degrade to raw tabular data and text cards.

---

### 2.3 `ml/features/feature_pipeline.py`
- **Why It Exists:** Constructs the mathematical feature store required for time-series demand forecasting.
- **Problem It Solves:** Solves the time-series target leakage problem by enforcing strict temporal separation. Ensures all rolling means, standard deviations, and lags observe only past information ($T-1$).
- **What It Imports:** `pandas`, `numpy`, `ml.features.data_extractor.DataExtractor`.
- **What Calls It:** Invoked by `ml/forecasting/model_trainer.py`, `ml/experiments/experiment_runner.py`, and `frontend/app.py` (Tab 4).
- **Key Methods:**
  - `build_feature_matrix()`: Ingests raw continuous calendar grid and outputs 7,300 rows $\times$ 48 engineered features.
  - `compute_lag_features(df)`: Creates lags 1, 7, 14, 28 for target demand.
  - `compute_rolling_features(df)`: Computes rolling means, sums, and standard deviations over 7, 14, 28-day windows on `demand_units.shift(1)`.
  - `compute_calendar_cyclical(df)`: Computes day-of-week and month cyclical sine/cosine transformations ($\sin(2\pi d / 7)$, $\cos(2\pi d / 7)$).
- **Inputs & Outputs:** Input: Raw database extraction DataFrame; Output: Clean, leakage-free numeric matrix ($X, y$).
- **Consequence of Removal / Failure:** Forecasting models cannot be trained or served; ML pipeline collapses.

---

### 2.4 `ml/inventory_decision/replenishment_service.py`
- **Why It Exists:** Bridges the gap between raw ML predictions ($\hat{y}$) and actual operational inventory decisions.
- **Problem It Solves:** Answers the core managerial questions: *"Should we reorder today?"* and *"How many units must we buy?"* under lead-time and demand variance.
- **What It Imports:** `pandas`, `numpy`, `scipy.stats`, `database.db_connection.get_connection`.
- **What Calls It:** Called by `frontend/app.py` (Inventory Analytics) and batch replenishment scripts.
- **Key Formulas & Methods:**
  - `calculate_safety_stock(d, L, sigma_d, sigma_L, service_level)`:
    $$SS = Z_{\alpha} \times \sqrt{L \cdot \sigma_d^2 + d^2 \cdot \sigma_L^2}$$
  - `calculate_reorder_point(d, L, SS)`:
    $$ROP = (d \times L) + SS$$
  - `generate_recommendations()`: Compares current inventory position against $ROP$ across all 20 SKUs and generates structured purchase recommendations.
- **Consequence of Removal / Failure:** Model forecasts remain abstract numbers without translating into actionable inventory purchase orders.

---

### 2.5 `backend/services/pos_ingestion_service.py`
- **Why It Exists:** Provides an enterprise-grade, transaction-safe Point-of-Sale sales intake pipeline.
- **Problem It Solves:** Prevents double-spending, inventory desynchronization, and duplicate billing when POS batches are uploaded or network retries occur.
- **What It Imports:** `hashlib`, `psycopg`, `database.db_connection.get_connection`.
- **What Calls It:** Called by `frontend/app.py` (POS Ingestion Center) and automated POS batch drop listeners.
- **Key Methods:**
  - `ingest_csv(csv_content)`: Validates format, maps SKU aliases/barcodes to canonical product IDs, computes payload SHA-256 hash to prevent duplicate batches, locks SKU inventory rows in alphabetical order using `SELECT ... FOR UPDATE`, writes dual-entry sales and inventory movement records, and decrements stock.
  - `reconcile_sales()`: Audits physical stock movement logs against financial sales logs and outputs a discrepancy status.
- **Consequence of Removal / Failure:** POS transactions cannot be safely ingested; inventory counts diverge from cash register sales.

---

### 2.6 `database/pool.py`
- **Why It Exists:** Manages reusable database sockets across concurrent Streamlit threads.
- **Problem It Solves:** Opening a new TCP socket and performing PostgreSQL authentication handshakes on every web interaction adds 100–300ms of latency and exhausts database process limits.
- **What It Imports:** `queue.LifoQueue`, `threading.Lock`, `psycopg`, `dotenv`.
- **What Calls It:** `database/db_connection.py`, `frontend/data/dashboard_queries.py`, backend services.
- **Key Methods:**
  - `checkout()`: Checks out an active connection from the pool within a 5-second timeout, replacing dead connections.
  - `checkin(conn)`: Returns the clean connection back to the queue for reuse.
  - `stats()`: Returns allocated connections, max pool size, and active connection counts.
- **Consequence of Removal / Failure:** High concurrent web traffic crashes PostgreSQL with "FATAL: too many connections".
