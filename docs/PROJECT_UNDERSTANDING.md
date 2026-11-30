# SmartInventoryDemandPrediction — Project Understanding

## 1. Main Project Objective
SmartInventoryDemandPrediction is an enterprise-grade retail demand forecasting and inventory replenishment decision support platform for a simulated electronics e-commerce enterprise.
The core objective is to replace traditional static inventory thresholds with data-driven predictive replenishment:
1. **Accurately Forecast Next-Day Product Demand:** Predict next-day SKU unit demand ($\hat{y}_{t+1}$) using supervised machine learning with zero temporal data leakage.
2. **Optimize Inventory Replenishment:** Translate raw demand forecasts into dynamic Reorder Points ($ROP = d \cdot L + SS$) and statistical safety stock buffering against supplier delays and demand variance.
3. **Prevent Lost Sales & Working Capital Lockup:** Minimize stockout incidents while controlling warehousing holding costs.
4. **Streamline Store Operations:** Ingest point-of-sale (POS) transactions with deadlock-free row locking, intake supplier purchase invoices via multi-tier OCR, track wholesale commodity price volatility, and monitor production data drift.

---

## 2. Actual System Architecture & Verified Technologies

```mermaid
graph LR
    subgraph UI ["Streamlit Frontend (1.32+)"]
        APP["frontend/app.py"]
        CHARTS["ui_charts.py (Plotly 7.1)"]
    end

    subgraph BACKEND ["Domain Services (backend/)"]
        POS["pos_ingestion_service.py"]
        MKT["market_intelligence_service.py"]
        AUTH["auth_service.py (PBKDF2)"]
        RBAC["rbac.py"]
    end

    subgraph ML ["ML Subsystem (ml/)"]
        FEAT["feature_pipeline.py (48 Features)"]
        MODEL["model_trainer.py (HistGradientBoosting)"]
        REPLENISH["replenishment_service.py (ROP & SS)"]
        SIM["simulation_engine.py (Monte Carlo)"]
    end

    subgraph STORE ["Persistence Layer"]
        POOL["database/pool.py (Thread-Safe Pool)"]
        PG[("PostgreSQL 17/18")]
        LOCAL[("Fallback: data/raw_43/ (SQLite)")]
    end

    APP --> CHARTS
    APP --> POS
    APP --> MKT
    APP --> AUTH
    APP --> FEAT
    APP --> REPLENISH
    APP --> POOL
    POOL --> PG
    POOL -.->|Fallback| LOCAL
```

### Technology Matrix:
- **Presentation:** Streamlit `1.32+`, Plotly `7.1.0` *(No React or Node server)*.
- **Backend / Services:** Pure Python domain services in `backend/services/` *(No detached FastAPI/Flask microservice layer; direct service integration)*.
- **Primary Database:** PostgreSQL 17/18 with custom thread-safe `ConnectionPool` (`database/pool.py`) using `psycopg 3.1+`.
- **Offline Fallback Database:** In-memory SQLite populated from static CSVs (`database/local_data.py`).
- **Machine Learning:** `scikit-learn 1.4+` (`HistGradientBoostingRegressor`, `Ridge`, `RandomForestRegressor`), NumPy `1.26+`, Pandas `2.2+`.
- **OCR Engine:** Multi-backend router in `frontend/utils/ocr_service.py` (Windows Media OCR, Tesseract, PaddleOCR fallback).
- **Authentication:** PBKDF2-HMAC-SHA256 password hashing with 100,000 iterations and 256-bit cryptographically secure session tokens.

---

## 3. End-to-End Data Flow

```text
[1. Data Generation / Ingestion]
   ├── Synthetic Retail Simulator (data_generator/__main__.py: 365 days, 20 SKUs, 18,152 sales)
   ├── POS Transaction Batches (backend/services/pos_ingestion_service.py: SHA-256 deduplicated)
   └── Supplier Purchase Invoices (frontend/utils/ocr_service.py: Multi-tier OCR extraction)
         │
         ▼
[2. Database Persistence (ACID Relational Store)]
   ├── PostgreSQL Schema (categories, products, suppliers, customers, promotions, sales, inventory)
   ├── Concurrency Control (SELECT ... FOR UPDATE alphabetical row locking)
   └── Same-Day Daily UPSERT (Increment units_received and closing_stock; preserve opening_stock)
         │
         ▼
[3. Zero-Leakage Feature Store (ml/features/feature_pipeline.py)]
   ├── Continuous 365-Day Cartesian Grid (20 products × 365 days = 7,300 rows)
   ├── Shifted Target (shift(1)) for all rolling statistics (7, 14, 28 days) and lags (1, 7, 14, 28)
   └── Inventory Precedence: prev_day_closing_stock (T-1) and opening_stock (T) only
         │
         ▼
[4. Machine Learning Forecasting (ml/forecasting/)]
   ├── 5-Fold Expanding Window Temporal Cross-Validation (Chronological, zero lookahead)
   ├── Hyperparameter Grid Search (learning_rate=0.05, max_iter=150, min_samples_leaf=20)
   ├── HistGradientBoosting Model (Test MAE=1.95 units, WAPE=9.11%, R²=0.88)
   └── Model Registry (artifacts/models/ with SHA-256 binary validation)
         │
         ▼
[5. Statistical Replenishment & Decision Engine (ml/inventory_decision/)]
   ├── Lead-Time Demand Calculation (d × L)
   ├── Safety Stock Formula under Demand & Lead-Time Variance (Z * sqrt(L*sigma_d^2 + d^2*sigma_L^2))
   ├── Reorder Point (ROP = Lead-Time Demand + Safety Stock)
   └── 30-Day Monte Carlo Inventory Simulation (Conservative vs Balanced vs Aggressive)
         │
         ▼
[6. Interactive Streamlit Presentation Layer (frontend/app.py)]
   ├── Executive Dashboard & True Demand Breakdown (Observed Sales + Lost Sales)
   ├── Product Price Elasticity Bubble Scatter (Price vs Demand vs Revenue)
   ├── Reorder Point Flagging (Dynamic Red Highlight when Stock <= ROP)
   ├── 12-Section Academic AI/ML Pipeline Tabs & Explainability
   └── Role-Based Access Control (Admin, Inventory Manager, Procurement Manager, Analyst, Cashier)
```

---

## 4. Main Machine Learning Task Specification
- **Task Type:** Multi-series time-series regression.
- **Target Variable:** `demand_units` (true customer demand = realized sales + stockout lost sales).
- **Target Frequency:** Daily product-level aggregates.
- **Prediction Horizon:** $h = 1$ day ahead (next calendar day).
- **Evaluation Split:** Final 45 days (2025-11-16 to 2025-12-31, 918 observations) held out as untouched test data.
- **Primary Evaluation Metric:** Weighted Absolute Percentage Error (WAPE = 9.11%) and Mean Absolute Error (MAE = 1.95 units).
