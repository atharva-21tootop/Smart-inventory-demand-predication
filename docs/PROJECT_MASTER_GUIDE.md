# SmartInventoryDemandPrediction — Complete Project Master Guide
> **ALL FOUR MEMBERS MUST READ THIS DOCUMENT COMPLETELY BEFORE THE EXAMINATION.**

---

## SECTION 1 — Complete Project Introduction

### Project Title
**Smart Inventory & Demand Intelligence**  
*(Repository name: SmartInventoryDemandPrediction)*

### Problem Statement
Retail and electronics businesses frequently overstock slow-moving products (wasting capital) or understock fast-selling items (losing revenue and customers). Making the right stocking decision requires predicting how much of each product will be sold in the near future — a task that is difficult for a human manager to do accurately across 20+ products every day.

### Why This Project Was Developed
Traditional inventory methods use static rules like "reorder when stock drops below 100 units." These rules ignore seasonal trends, promotional effects, day-of-week patterns, and supplier lead times. This project demonstrates how machine learning can automate and improve these decisions.

### Real-World Problem Addressed
A retail store manager needs to know, every day:
1. Which products will run out of stock in the next 7–14 days?
2. How much should be ordered, and from which supplier?
3. Which promotions are actually driving sales?
4. Which customers have the highest return value?
5. Are suppliers delivering on time?

### Project Objectives
1. Generate a realistic synthetic retail dataset covering one full year (365 days, 20 SKUs).
2. Build a data engineering pipeline that cleans, validates, and loads data into PostgreSQL.
3. Build a machine learning pipeline that forecasts daily demand per product.
4. Convert forecasts into actionable inventory replenishment recommendations.
5. Build a Streamlit dashboard with 9 pages showing business insights.
6. Implement role-based access control, secure authentication, and an invoice OCR scanner.
7. Test all components with an automated test suite (222 tests).

### Project Scope
- **In Scope:** Synthetic retail data, ML demand forecasting, PostgreSQL + SQLite backend, Streamlit frontend, RBAC security, invoice OCR, POS ingestion.
- **Out of Scope:** Real-time cloud deployment, production POS hardware, actual customer payment processing.

### Target Users
| Role | Use Case |
|------|----------|
| Store Manager / Admin | Full dashboard access, approve invoices, manage users |
| Inventory Manager | Track stock levels, approve replenishments |
| Procurement Manager | View supplier performance, approve purchase orders |
| Analyst | Train ML models, view forecasts, export reports |
| Viewer / Read-Only | View dashboards, cannot modify data |

### Main Functionalities
1. **9-Page Analytics Dashboard** — Overview, Sales, Products, Inventory, Promotions, Suppliers, Customers, Invoice Scanner, AI/ML Pipeline.
2. **ML Demand Forecasting** — HistGradientBoosting trained on 48 engineered features.
3. **Inventory Replenishment Engine** — Calculates ROP, safety stock, and order quantities.
4. **Invoice OCR Scanner** — Scans supplier invoices using WinOCR / Tesseract / PaddleOCR.
5. **POS Ingestion** — Idempotent CSV/JSON batch ingestion with SHA-256 deduplication.
6. **RBAC Security** — 5 roles, 8 permissions, PBKDF2-HMAC-SHA256 password hashing.
7. **CEDA Agmarknet Integration** — Auxiliary wholesale market price feed (Phase 8, decoupled).
8. **Monte Carlo Simulation** — Inventory scenario analysis engine.
9. **Drift Monitoring** — PSI + KS-test on live prediction distributions.
10. **222-test automated test suite** — 100% pass rate verified.

### Business Value
- Reduces stockout rate through proactive ML-driven reorder alerts.
- Reduces overstock by ordering only what the forecast demands.
- Accelerates invoice processing from hours to minutes using OCR.
- Provides management with actionable, data-driven insights rather than raw numbers.

### Current Limitations
- Dataset is **100% synthetic** — real-world validation has not been performed.
- OCR accuracy depends on installed local engines (WinOCR > Tesseract > PaddleOCR).
- CEDA Agmarknet data is agricultural commodity pricing (Wheat, Rice, Onion) — it is **completely decoupled** from the electronics demand forecasting pipeline and is a Phase 8 market intelligence demo.
- Forecast horizon is 1-step-ahead (next day) per product per day.

---

## SECTION 2 — Complete Architecture

### Simple Explanation (Plain Language)
When you open the application, Streamlit loads `frontend/app.py`. This file draws the sidebar navigation and connects to PostgreSQL to fetch data. When you switch pages (e.g., "Inventory Analytics"), Streamlit runs the relevant section of app.py, which calls `dashboard_queries.py` to run SQL queries, then passes the result to `ui_charts.py` to draw interactive Plotly charts.

The ML pipeline is a separate offline process: you run `ml/forecasting/` scripts to train the model, which saves a `.joblib` file. The forecasting service (`forecast_service.py`) then loads this file and generates predictions for the inventory engine.

### Overall Application Architecture (Mermaid)

```mermaid
flowchart TD
    subgraph USER["User Browser"]
        UI["Streamlit App\nfrontend/app.py"]
    end

    subgraph FRONTEND["Frontend Layer"]
        DQ["Dashboard Queries\nfrontend/data/dashboard_queries.py"]
        UC["UI Charts Library\nfrontend/utils/ui_charts.py"]
        OCR["OCR Service\nfrontend/utils/ocr_service.py"]
        INV_DB["Invoice DB\nfrontend/utils/invoice_db.py"]
    end

    subgraph BACKEND["Backend Services"]
        AUTH["Auth Service\nbackend/security/auth_service.py"]
        RBAC["RBAC Module\nbackend/security/rbac.py"]
        POS["POS Ingestion\nbackend/services/pos_ingestion_service.py"]
        CEDA["CEDA Client\nbackend/services/ceda_client.py"]
        BACKUP["Backup Service\ndatabase/backup_service.py"]
    end

    subgraph ML["Machine Learning Pipeline"]
        DG["Data Generator\ndata_generator/__main__.py"]
        ETL["ETL Pipeline\netl/pipeline.py"]
        FP["Feature Pipeline\nml/features/feature_pipeline.py"]
        MT["Model Trainer\nml/forecasting/model_trainer.py"]
        FS["Forecast Service\nml/inventory_decision/forecast_service.py"]
        RS["Replenishment\nml/inventory_decision/replenishment_service.py"]
        SIM["Monte Carlo Sim\nml/inventory_decision/simulation/engine.py"]
        DM["Drift Monitor\nml/monitoring/drift_monitor.py"]
    end

    subgraph DB["Database Layer"]
        PG["PostgreSQL 17\nsmart_inventory DB"]
        POOL["Connection Pool\ndatabase/pool.py"]
        SQLITE["SQLite Fallback\ndatabase/local_data.py"]
    end

    UI --> DQ
    UI --> UC
    UI --> OCR
    UI --> INV_DB
    UI --> AUTH
    UI --> RBAC
    DQ --> POOL
    POOL --> PG
    POOL -.fallback.-> SQLITE
    INV_DB --> POOL
    POS --> POOL
    AUTH --> POOL
    DG --> ETL
    ETL --> PG
    FP --> MT
    MT --> FS
    FS --> RS
    RS --> SIM
    PG --> FP
    DM --> FS
    CEDA -.market data.-> PG
```

### Complete Data Flow

```mermaid
flowchart LR
    A["data_generator/__main__.py\nseed=42, 365 days\n20 SKUs, 500 customers"] -->|CSV files| B["data/raw/ CSVs\n8 tables: products, categories,\nsuppliers, customers, promotions,\nsales, inventory, purchase_orders"]
    B -->|ETL pipeline.py| C["PostgreSQL\nsmart_inventory DB\n15 tables"]
    C -->|dashboard_queries.py\nSQL aggregations| D["Streamlit Pages\n9 pages"]
    C -->|data_extractor.py| E["Feature Pipeline\nfeature_pipeline.py\n48 columns, 7300 rows"]
    E -->|model_trainer.py| F["Trained Model\nHistGradientBoostingRegressor\n.joblib artifact"]
    F -->|forecast_service.py| G["Demand Forecasts\nper product, per day"]
    G -->|replenishment_service.py| H["Inventory Recommendations\ninventory_recommendations.csv\nROP, Safety Stock, Order Qty"]
    H -->|app.py Inventory page| D
    C -.fallback.-> I["data/raw_43/ CSVs\nSQLite in-memory"]
    I -.-> D
```

### ML Training Workflow

```mermaid
flowchart TD
    A["PostgreSQL: inventory + sales tables"] --> B["data_extractor.py\nextract_sales_and_inventory()"]
    B --> C["feature_pipeline.py\naggregate_daily_demand()\n7300 rows × 20 products × 365 days"]
    C --> D["generate_calendar_features()\n11 cyclical + standard calendar cols"]
    C --> E["generate_lag_and_rolling_features()\n4 lags + 9 rolling stats\nShifted by 1 day — zero leakage"]
    C --> F["generate_inventory_context_features()\n4 previous-day stock cols"]
    C --> G["merge_promotion_features()\n2 promo cols"]
    D --> H["Master Feature Dataset\n7300 rows × 48 columns"]
    E --> H
    F --> H
    G --> H
    H --> I["preprocessor.py\nchronological_split()\nTrain: 2025-01-29 to 2025-09-30\nVal: 2025-10-01 to 2025-11-15\nTest: 2025-11-16 to 2025-12-31"]
    I --> J["model_trainer.py\nExpanding-window CV (3 folds)\non Train set only"]
    J --> K["Compare 7 models\n4 baselines + Ridge + RF + HistGB"]
    K --> L["Select Best: HistGradientBoosting\nCV MAE: 2.26, WAPE: 10.39%"]
    L --> M["Refit on Train+Val\nFinal test evaluation once"]
    M --> N["Test MAE: 1.9538\nTest WAPE: 9.11%\nTest R²: 0.88"]
    N --> O["Save: best_forecasting_model.joblib\nmodel_registry.json"]
```

### ML Inference Workflow

```mermaid
flowchart LR
    A["Load model\nforecast_service.py\n→ load best_forecasting_model.joblib"] --> B["Build inference feature row\nfor each product + today's date"]
    B --> C["Apply same 48-column\nfeature engineering as training"]
    C --> D["pipeline.predict(X_inference)"]
    D --> E["predicted_demand_units\nper product per day"]
    E --> F["replenishment_service.py\ncalculate_replenishment_recommendations()"]
    F --> G["ROP = LTD + SS\nSS = Z × σD × √L\nLTD = d_mean × L"]
    G --> H["inventory_recommendations.csv\nshowing: on_hand_stock, reorder_point,\norder_quantity, days_remaining, stockout_date"]
```

### POS Transaction Workflow

```mermaid
sequenceDiagram
    participant U as User/POS Terminal
    participant SVC as POSIngestionService
    participant DB as PostgreSQL
    participant INV as inventory table

    U->>SVC: ingest_csv(file) or ingest_json(payload)
    SVC->>SVC: Resolve SKU aliases → canonical product_id
    SVC->>SVC: SHA-256 hash of transaction row
    SVC->>DB: SELECT tx_hash FROM sales — dedup check
    alt Hash already exists
        SVC-->>U: DUPLICATE — skip row
    else New transaction
        SVC->>DB: BEGIN TRANSACTION
        SVC->>DB: SELECT … FOR UPDATE (sorted product_id order)
        SVC->>DB: INSERT INTO sales
        SVC->>DB: INSERT INTO inventory_movements (audit log)
        SVC->>INV: UPDATE closing_stock -= quantity
        SVC->>DB: COMMIT
        SVC-->>U: Ingested OK
    end
```

### User Authentication & Authorization Workflow

```mermaid
sequenceDiagram
    participant U as User
    participant APP as app.py (Streamlit)
    participant AUTH as auth_service.py
    participant RBAC as rbac.py
    participant DB as PostgreSQL users table

    U->>APP: Select role from sidebar dropdown
    APP->>APP: st.session_state["auth_role"] = selected_role
    APP->>RBAC: check_permission(role, permission)
    RBAC->>RBAC: Lookup ROLE_PERMISSIONS dict
    alt Permission granted
        RBAC-->>APP: True — show UI section
    else Permission denied
        RBAC-->>APP: False — display warning, block action
    end

    Note over AUTH,DB: Full auth flow (when login form used)
    U->>AUTH: authenticate(username, password)
    AUTH->>DB: SELECT user_id, password_hash FROM users
    AUTH->>AUTH: PBKDF2-HMAC-SHA256 verify (100K iterations)
    AUTH->>DB: INSERT INTO sessions (token, expires_at)
    AUTH-->>U: Session token (256-bit, 1-hour TTL)
```

---

## SECTION 3 — Dataset and Its Origin

> **Faculty Question: "Where did you obtain your dataset?"**
> 
> **Answer: Our entire retail dataset is internally generated synthetic data. There is NO external dataset download link, Kaggle URL, or public repository. The data is produced by `data_generator/__main__.py` using random seed 42.**

### Dataset 1: Synthetic Retail Dataset (PRIMARY)

| Property | Value |
|----------|-------|
| **Source** | Internally generated — `data_generator/__main__.py` |
| **Type** | 100% Synthetic |
| **External URL** | ❌ NONE — no Kaggle, no public dataset |
| **Seed** | `seed=42` for full reproducibility |
| **Date Range** | 2025-01-01 to 2025-12-31 (365 days) |
| **Local Paths** | `data/raw/` (CSV files) or `data/raw_43/` (43-day extension) |
| **Format** | CSV files (8 files) |

**What the generator creates:**
```
data_generator/__main__.py runs:
  generate_catalog(config)        → 20 products, 4 categories
  generate_suppliers(config)      → 4 suppliers with lead times
  generate_customers(500, rng)    → 500 customer profiles
  generate_promotions(config)     → 4 promotions
  run_simulation(...)             → daily demand, stockouts, purchase orders
  run_validations(...)            → integrity checks
```

**Output CSV files:**

| File | Records | Key Columns |
|------|---------|-------------|
| `products.csv` | 20 | product_id, product_name, category, base_price, cost_price, supplier_id |
| `categories.csv` | 4 | category_id, category_name |
| `suppliers.csv` | 4 | supplier_id, supplier_name, nominal_lead_time_days |
| `customers.csv` | 500 | customer_id, customer_name, region, segment |
| `promotions.csv` | 4 | promotion_id, discount_pct, start_date, end_date |
| `sales.csv` | 18,134 | sale_id, product_id, customer_id, date, quantity, unit_price, revenue |
| `inventory.csv` | 7,300 | product_id, date, opening_stock, closing_stock, true_demand, cens_tr |
| `purchase_orders.csv` | 259 | order_id, product_id, supplier_id, quantity_ordered, status |

**Key synthetic design:**
- Products: 4 categories — Electronics (Wearables, Cameras, Accessories, Audio)
- Each product has a `demand_pattern_class` (seasonal, steady, promotional-spike, etc.)
- `true_demand` = `observed_units_sold + lost_sales_units` (restores censored stockout demand)
- `cens_tr` column flags stockout periods (demand was censored — no stock available to sell)

### Dataset 2: Feature Engineering Dataset (DERIVED)

| Property | Value |
|----------|-------|
| **Source** | Built by `ml/features/feature_pipeline.py` from Dataset 1 |
| **Local Path** | `data/processed/stage10/feature_dataset.parquet` or `.csv` |
| **Rows** | 7,300 (20 products × 365 days) |
| **Columns** | 48 (see Section 5 for full list) |
| **Purpose** | Direct input to ML model training |

### Dataset 3: CEDA Agmarknet Market Intelligence Data (AUXILIARY)

| Property | Value |
|----------|-------|
| **Source** | CEDA Agmarknet API (Government of India wholesale price database) |
| **Type** | Real external API — agricultural commodity prices |
| **Purpose** | Phase 8 market intelligence demo (Wheat, Rice, Onion prices) |
| **Storage** | `market_data` table in PostgreSQL |
| **Status** | ⚠️ COMPLETELY DECOUPLED from electronics demand forecasting |
| **Implementation** | `backend/services/ceda_client.py` with HTTP 429 backoff and offline fallback |

> **IMPORTANT FOR VIVA:** When faculty ask about "wheat and rice data in the app", explain:
> The CEDA Agmarknet feed shows government wholesale commodity market prices. This is a Phase 8 auxiliary intelligence feature that demonstrates how a retail business might also monitor raw material or commodity costs. It has ZERO connection to the electronics demand forecasting model. The two data streams are completely independent in the codebase.

---

## SECTION 4 — Database Explanation

### Technologies Used

| Database | Usage | Why |
|----------|-------|-----|
| **PostgreSQL 17** | Primary production database | ACID compliance, row-level locking, concurrent access |
| **SQLite (in-memory)** | Fallback when PostgreSQL is unavailable | Zero-setup offline operation |

### Connection Architecture

**File:** `database/db_connection.py`

```python
def get_connection(dbname=None, use_pool=False):
    # Pool path: returns connection from ConnectionPool (database/pool.py)
    # Direct path: psycopg.connect() with 3-second timeout
    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "5432")
    db   = os.getenv("DB_NAME", "smart_inventory")
    user = os.getenv("DB_USER", "postgres")
    # Credentials loaded from .env file via python-dotenv
```

**File:** `database/pool.py`

The `ConnectionPool` class uses Python's `queue.LifoQueue` (Last-In-First-Out):
- **min_connections = 2** (pre-seeded at startup)
- **max_connections = 10** (concurrent user limit)
- **timeout = 5 seconds** (maximum wait for a free connection)
- Health check on every checkout: `SELECT 1` ping
- Idle connections > 300 seconds are replaced with fresh ones

**Fallback mechanism** (`database/local_data.py`):
```python
def _dataset_dir() -> Path:
    # Searches: data/raw/, data/raw_43/, data/demo_generated/, data/raw_42/
    # Returns first directory containing all 8 required CSV files
```

### Important Tables (PostgreSQL)

| Table | Purpose | Key Columns |
|-------|---------|-------------|
| `products` | Master product catalog | product_id (PK), product_name, category_id (FK), supplier_id (FK), base_price, cost_price |
| `categories` | Product category definitions | category_id (PK), category_name |
| `suppliers` | Supplier master data | supplier_id (PK), supplier_name, nominal_lead_time_days |
| `customers` | Customer profiles | customer_id (PK), customer_name, segment, region |
| `sales` | Individual sales transactions | sale_id (PK), product_id (FK), customer_id (FK), date, quantity, revenue, tx_hash |
| `inventory` | Daily stock snapshot per product | product_id (FK), date, opening_stock, closing_stock, true_demand, cens_tr |
| `purchase_orders` | Supplier purchase orders | order_id (PK), product_id (FK), supplier_id (FK), quantity_ordered, status |
| `promotions` | Promotion definitions | promotion_id (PK), discount_pct, start_date, end_date |
| `users` | Authentication accounts | user_id (PK), username, password_hash, role, status |
| `sessions` | Active login sessions | session_id (PK), user_id (FK), token, expires_at |
| `invoices` | Scanned invoice records | invoice_id (PK), file_hash, status, supplier_id (FK) |
| `inventory_movements` | Audit log of stock changes | movement_id (PK), product_id (FK), quantity_delta, movement_type |
| `market_data` | CEDA commodity prices | commodity, market, price, date |

### ER Diagram (Simplified)

```mermaid
erDiagram
    categories {
        int category_id PK
        string category_name
    }
    suppliers {
        int supplier_id PK
        string supplier_name
        int nominal_lead_time_days
    }
    products {
        string product_id PK
        string product_name
        int category_id FK
        int supplier_id FK
        float base_price
        float cost_price
        string popularity_class
        string demand_pattern_class
    }
    customers {
        string customer_id PK
        string customer_name
        string segment
        string region
    }
    sales {
        string sale_id PK
        string product_id FK
        string customer_id FK
        date date
        int quantity
        float revenue
        string tx_hash
    }
    inventory {
        string product_id FK
        date date
        int opening_stock
        int closing_stock
        int true_demand
        int cens_tr
    }
    purchase_orders {
        string order_id PK
        string product_id FK
        int supplier_id FK
        int quantity_ordered
        string status
    }
    promotions {
        string promotion_id PK
        float discount_pct
        date start_date
        date end_date
    }
    users {
        int user_id PK
        string username
        string password_hash
        string role
        string status
    }
    sessions {
        uuid session_id PK
        int user_id FK
        string token
        datetime expires_at
    }

    categories ||--o{ products : "has"
    suppliers ||--o{ products : "supplies"
    products ||--o{ sales : "sold in"
    customers ||--o{ sales : "made by"
    products ||--o{ inventory : "tracked in"
    products ||--o{ purchase_orders : "ordered in"
    suppliers ||--o{ purchase_orders : "fulfilled by"
    users ||--o{ sessions : "has"
```

### How Transactions Work
PostgreSQL uses ACID transactions. In invoice approval (`frontend/utils/invoice_db.py`):
1. `BEGIN` transaction
2. `SELECT … FOR UPDATE` on inventory rows (sorted by product_id to prevent deadlocks)
3. `INSERT/UPDATE` inventory records with UPSERT (`ON CONFLICT DO UPDATE`)
4. `COMMIT` on success, `ROLLBACK` on any failure

---

## SECTION 5 — Complete ML Pipeline

### Prediction Problem
- **Task:** Supervised regression — predict daily demand (units sold) for each product.
- **Target variable:** `demand_units` = `observed_units_sold + lost_sales_units`
- **Why not just units_sold?** During stockouts, sales are zero (not because demand is zero, but because there's no stock). `true_demand` from the inventory table restores this censored demand.
- **Forecast horizon:** 1-day-ahead (next day) per product.

### Chronological Train/Validation/Test Split

```
2025-01-01 ──────── 2025-01-28 (warmup, dropped — insufficient lag history)
2025-01-29 ─────────────────────────────────── 2025-09-30  TRAIN (244 days)
2025-10-01 ──────────────────── 2025-11-15                 VALIDATION (46 days)
2025-11-16 ───────────────── 2025-12-31                    TEST (46 days) — touched ONCE
```
> **Why chronological?** Unlike random splits, chronological splitting prevents the model from seeing "future" data during training, which would cause data leakage and inflated performance metrics.

### Feature Engineering (48 Columns Total)

**File:** `ml/features/feature_pipeline.py`

| Group | Features | Count |
|-------|---------|-------|
| Entity Keys | product_id, date | 2 |
| Target | demand_units | 1 |
| Quality Flags | is_zero_demand_inferred, has_prev_day_inventory, has_sufficient_history_28d | 3 |
| Descriptive Metadata | product_name, category_id, category_name, supplier_id, stock_unit, base_price, cost_price, popularity_class, demand_pattern_class, year | 10 |
| Autoregressive Lags | demand_lag_1, demand_lag_7, demand_lag_14, demand_lag_28 | 4 |
| Rolling Statistics | rolling_mean_7/14/28, rolling_sum_7/14/28, rolling_std_7/14/28 | 9 |
| Behavioral/Trend | days_since_last_sale, demand_trend_ratio_7_28 | 2 |
| Calendar (Standard) | day_of_week, day_of_month, week_of_year, month, quarter, is_weekend | 6 |
| Calendar (Cyclical) | day_of_week_sin, day_of_week_cos, month_sin, month_cos | 4 |
| Previous-Day Inventory | prev_day_opening_stock, prev_day_closing_stock, prev_day_units_received, prev_day_stockout_flag | 4 |
| Pricing | base_price, cost_price | (covered above) |
| Promotions | promotion_active, promotion_discount_pct | 2 |
| **Total** | | **48** |

**Zero-Leakage Guarantee:**
```python
# From feature_pipeline.py — generate_lag_and_rolling_features()
# Step 1: shift target by 1 day first
previous_demand = group["demand_units"].shift(1)
# Step 2: ALL rolling stats computed on previous_demand, not current demand
rolling_mean_7 = previous_demand.rolling(window=7, min_periods=1).mean()
# → Today's features NEVER include today's demand
```

### Baseline Models (Deterministic)

| Model | Description | CV MAE | CV WAPE |
|-------|-------------|--------|---------|
| Naive Lag-1 | Predict yesterday's demand | 3.1305 | 14.39% |
| Seasonal Naive Lag-7 | Predict same weekday last week | 2.9784 | 13.68% |
| Moving Average 7d | Average of last 7 days | 2.5814 | 11.86% |
| Moving Average 28d | Average of last 28 days | 2.4647 | 11.33% |

### ML Algorithms (Scikit-learn Pipelines)

| Model | Key Parameters | CV MAE | CV WAPE |
|-------|---------------|--------|---------|
| **Ridge Regression** | alpha=1.0 | 2.2988 | 10.56% |
| **Random Forest** | n_estimators=50, max_depth=8, min_samples_leaf=5 | 2.1924 | 10.07% |
| **HistGradientBoosting** ⭐ | learning_rate=0.05, max_iter=150, max_depth=8, l2=1.0 | 2.2621 | 10.39% |

> **Why HistGradientBoosting was selected?**  
> Random Forest has slightly better CV MAE, but HistGradientBoosting is selected because it natively handles missing values (important for lag features in early training rows), has built-in L2 regularization, and shows more stable variance across folds. The final test MAE after refitting on Train+Val is **1.9538** (better than CV MAE because more data is available for refitting).

### Expanding-Window Cross-Validation

**File:** `ml/forecasting/model_trainer.py` → `generate_expanding_window_cv_folds()`

The function creates 3 chronological folds within the training period:

| Fold | Train Period | Eval Period | HistGB MAE |
|------|-------------|-------------|-----------|
| 1 | 2025-01-29 → 2025-05-28 | 2025-05-29 → 2025-07-08 | 2.4514 |
| 2 | 2025-01-29 → 2025-07-08 | 2025-07-09 → 2025-08-18 | 2.1882 |
| 3 | 2025-01-29 → 2025-08-18 | 2025-08-19 → 2025-09-30 | 2.1466 |

Each fold's training window **expands** (never shrinks), mimicking real production use.

### Hyperparameter Tuning

**File:** `artifacts/experiments/hyperparameter_results.csv`  
**Best params saved to:** `artifacts/experiments/best_hyperparameters.json`

```json
{
  "hist_gradient_boosting": {
    "learning_rate": 0.05,
    "max_iter": 150,
    "max_depth": 8,
    "l2_regularization": 1.0
  }
}
```

### Evaluation Metrics (Actual Verified Results)

**Source file:** `artifacts/metrics/test_metrics.json`

| Metric | Value | Explanation |
|--------|-------|-------------|
| **Test MAE** | **1.9538 units** | Average absolute error per product per day |
| **Test RMSE** | **2.8789 units** | Root mean squared error (penalizes large errors) |
| **Test WAPE** | **9.11%** | Weighted Absolute Percentage Error — MAE / mean(actual) |
| **Test MBE (Bias)** | **+0.0394 units** | Slight positive bias (model marginally over-predicts) |
| **Test sMAPE** | **9.55%** | Symmetric Mean Absolute Percentage Error |
| **Test R²** | **0.88** | 88% of demand variance explained by the model |
| Sample count | 918 | Test observations evaluated |

**Error analysis by segment:**
- High-demand products MAE: 2.5913
- Low-demand products MAE: 1.3621
- Stockout periods MAE: 13.635 (expected — demand is censored during stockouts)
- Non-stockout MAE: 1.954

### Inventory Replenishment Formula

**File:** `ml/inventory_decision/replenishment_service.py`

```
Safety Stock (SS) = Z × σD × √L
  where: Z = 1.645 (95% service level z-score)
         σD = historical daily demand standard deviation
         L  = supplier lead time in days

Lead Time Demand (LTD) = d_mean × L
  where: d_mean = historical average daily demand

Reorder Point (ROP) = LTD + SS

Inventory Position = available_stock + open_purchase_orders

If Inventory Position ≤ ROP → Reorder Needed
Order Quantity = max(MOQ=50, ceil(deficit / 10) × 10)

Days of Stock Remaining = available_stock / d_mean
Stockout Date = today + days_of_stock_remaining
```

---

## SECTION 6 — Complete Frontend Explanation

### Application Entry Point
**File:** `frontend/app.py` (1,479 lines)

```python
# Line 63-65
st.set_page_config(page_title="SMART INVENTORY & DEMAND INTELLIGENCE", layout="wide")
st.title("SMART INVENTORY & DEMAND INTELLIGENCE")

# Lines 70-80: 9 navigation pages
NAVIGATION_PAGES = [
    "Dashboard / Overview", "Sales Analytics", "Product Analytics",
    "Inventory Analytics", "Promotion Analytics", "Supplier Analytics",
    "Customer Analytics", "Invoice Scanner", "AI/ML Pipeline"
]
```

### Page-by-Page Explanation

#### Page 1: Dashboard / Overview
- **Purpose:** Executive summary — one-glance health of the business
- **Business Insights:** Total Revenue, Total Units Sold, Average Order Value, Stockout Rate, Lost Sales Value (not raw DB counts)
- **Charts:** `plot_sales_trend()` — daily units + 7-day rolling average; top products bar chart; lost sales by product
- **Data Source:** `get_overall_metrics()`, `get_sales_trend()`, `get_top_products_units()`, `get_lost_sales_by_product()`
- **Tables:** `sales`, `inventory`, `products`

#### Page 2: Sales Analytics
- **Purpose:** Deep dive into sales performance over time
- **Business Insights:** Revenue growth/decline by week, demand vs observed comparison (shows how much was lost to stockouts)
- **Charts:** `plot_demand_vs_observed()`, `plot_sales_trend()`, `plot_category_units_sold()`
- **Key Insight Formula:** `Lost Sales Value = (true_demand - units_sold) × base_price`

#### Page 3: Product Analytics
- **Purpose:** Per-product performance, price elasticity, ABC classification
- **Charts:** `plot_price_vs_demand()` bubble chart (price × demand × revenue), `plot_category_comparison()`, demand histogram, boxplot
- **Data Source:** `get_product_details()` — joins products + sales + inventory

#### Page 4: Inventory Analytics
- **Purpose:** Stock levels, reorder alerts, ML recommendations
- **Business Insights:** Which products are below reorder point; estimated stockout dates; recommended order quantities
- **Charts:** `plot_stock_vs_reorder()` (current stock vs ROP), `plot_days_of_stock()`, `plot_stockout_timeline()`
- **Data Source:** `artifacts/reports/inventory_recommendations.csv` (generated by replenishment_service.py)

#### Page 5: Promotion Analytics
- **Purpose:** Measure promotional effectiveness
- **Business Insights:** Revenue lift during promotion vs baseline; discount ROI; units uplift
- **Charts:** `plot_promotion_revenue_lift()`, comparison bar charts
- **Data Source:** `get_promotion_metrics()`

#### Page 6: Supplier Analytics
- **Purpose:** Supplier performance dashboard (OTIF — On Time In Full)
- **Business Insights:** Which suppliers are delivering late; order fulfillment rates; lead time variance
- **Charts:** `plot_supplier_otif()`, delivery performance gauges
- **Data Source:** `get_supplier_metrics()`

#### Page 7: Customer Analytics
- **Purpose:** Customer segmentation, RFM (Recency, Frequency, Monetary) analysis
- **Business Insights:** High-value customers, purchasing patterns, segment comparison
- **Charts:** Scatter plots, bar charts
- **Data Source:** `get_customer_metrics()`

#### Page 8: Invoice Scanner
- **Purpose:** OCR-based supplier invoice processing and stock update
- **Workflow:**
  1. Upload invoice image (JPG/PNG/PDF)
  2. OCR extracts line items (WinOCR → Tesseract → PaddleOCR fallback chain)
  3. `invoice_parser.py` extracts product names, quantities, unit prices
  4. `product_matcher.py` matches extracted names to catalog products
  5. User reviews and approves/rejects parsed items
  6. On approval: `approve_invoice_and_update_stock()` runs transaction-safe UPSERT to inventory
- **Deduplication:** SHA-256 hash of invoice content prevents reprocessing same invoice

#### Page 9: AI/ML Pipeline
- **Purpose:** Demonstrate the full ML pipeline with 12 interactive tabs
- **Tabs:** EDA, Feature Engineering, Training, Baseline Comparison, CV Results, Hyperparameters, Model Comparison, Feature Importance, Actual vs Predicted, Residual Analysis, Drift Monitoring, Inventory Simulation
- **Charts:** All charts from `frontend/utils/ui_charts.py` — Plotly interactive
- **Data Source:** `artifacts/` directory JSON/CSV files

### Difference Between KPI, Insight, Trend, Forecast, Recommendation, Alert

| Term | Definition | Example in This App |
|------|-----------|---------------------|
| **KPI** | A key numeric business metric | Total Revenue: ₹4,23,500 this month |
| **Insight** | An interpreted finding from data | "Product X drives 34% of revenue despite being 5% of SKUs" |
| **Trend** | Direction of change over time | "Sales growing at 8% month-over-month" |
| **Forecast** | ML prediction of future value | "PROD_002 expected demand: 12 units tomorrow" |
| **Recommendation** | Action suggested from insight/forecast | "Reorder 150 units of PROD_005 — stockout in 4 days" |
| **Alert** | Threshold-based notification | "🔴 PROD_007: Inventory position below ROP" |

---

## SECTION 7 — POS and External Integrations

### POS Ingestion Workflow (`backend/services/pos_ingestion_service.py`)

1. **Input:** CSV or JSON batch from POS terminal
2. **SKU Resolution:** `resolve_product_id()` maps barcodes/aliases to canonical PROD_XXX IDs
3. **SHA-256 Deduplication:**
   ```python
   tx_hash = hashlib.sha256(f"{product_id}|{date}|{quantity}|{customer_id}".encode()).hexdigest()
   ```
4. **Row Locking (Deadlock Prevention):** Products locked in sorted alphabetical order
5. **Dual Audit Entry:** `sales` table + `inventory_movements` table (immutable log)
6. **Stock Deduction:** `UPDATE inventory SET closing_stock = closing_stock - quantity`

### Invoice OCR Workflow (`frontend/utils/ocr_service.py`)

**Engine priority chain:**
1. **PaddleOCR-VL 1.6** (Local VLM — most accurate for structured documents)
2. **Windows Media OCR** (WinOCR — built-in Windows 10/11, fast)
3. **Tesseract OCR** (open-source fallback)

**Files involved:**
- `frontend/utils/ocr_service.py` — engine detection and OCR execution
- `frontend/utils/invoice_parser.py` — extracts line items from OCR text
- `frontend/utils/product_matcher.py` — fuzzy matches extracted names to catalog
- `frontend/utils/invoice_db.py` — saves to DB, approves, updates inventory
- `frontend/utils/invoice_storage.py` — file storage coordination

### CEDA Agmarknet Integration (`backend/services/ceda_client.py`)

- **Purpose:** Fetches wholesale commodity prices (Wheat, Rice, Onion) from Indian government Agmarknet database
- **HTTP 429 Handling:** Exponential backoff on rate-limit responses
- **Offline Fallback:** Synthetic Wheat/Rice/Onion data served when API is unavailable
- **Storage:** Saved to `market_data` table in PostgreSQL
- **⚠️ Note:** This is entirely separate from the electronics product forecasting pipeline

---

## SECTION 8 — Security and User Roles

### Authentication (`backend/security/auth_service.py`)

**Password Hashing:**
```python
PBKDF2_ITERATIONS = 100_000
salt = os.urandom(16)   # 16-byte random salt
key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
stored = f"pbkdf2_sha256${iterations}${salt_hex}${key_hex}"
```

**Verification (Constant-Time):**
```python
hmac.compare_digest(computed_key, expected_key)
# Prevents timing attacks — comparison takes same time regardless of match position
```

**Session Tokens:**
```python
token = secrets.token_urlsafe(32)   # 256-bit cryptographically secure token
expires_at = datetime.now() + timedelta(seconds=3600)   # 1-hour TTL
```

### Default Seed Users (`auth_service.py` → `seed_default_users()`)

| Username | Password | Role |
|----------|----------|------|
| admin | Admin#@2026 | ADMIN |
| inventory_mgr | InvMgr#@2026 | INVENTORY_MANAGER |
| procurement_mgr | ProcMgr#@2026 | PROCUREMENT_MANAGER |
| analyst | Analyst#@2026 | ANALYST |
| viewer | Viewer#@2026 | READONLY |

### RBAC Permission Matrix (`backend/security/rbac.py`)

| Permission | ADMIN | INVENTORY_MANAGER | PROCUREMENT_MANAGER | ANALYST | READONLY |
|-----------|-------|------|------|-------|------|
| VIEW_ANALYTICS | ✅ | ✅ | ✅ | ✅ | ✅ |
| APPROVE_INVOICE | ✅ | ✅ | ✅ | ❌ | ❌ |
| INGEST_POS | ✅ | ✅ | ❌ | ❌ | ❌ |
| TRIGGER_TRAINING | ✅ | ❌ | ❌ | ✅ | ❌ |
| SYNC_MARKET | ✅ | ❌ | ✅ | ✅ | ❌ |
| CREATE_BACKUP | ✅ | ❌ | ❌ | ❌ | ❌ |
| EXPORT_DATA | ✅ | ✅ | ✅ | ✅ | ❌ |
| MANAGE_USERS | ✅ | ❌ | ❌ | ❌ | ❌ |

### `@require_permission` Decorator Usage

```python
from backend.security.rbac import require_permission, PERM_APPROVE_INVOICE

@require_permission(PERM_APPROVE_INVOICE)
def approve_invoice_and_update_stock(invoice_id, role="ADMIN"):
    # This function will raise PermissionDeniedError if role lacks APPROVE_INVOICE
    ...
```

### SQL Injection Prevention
All database queries in `dashboard_queries.py` use **parameterized queries**:
```python
cur.execute("SELECT * FROM products WHERE product_id = %s", (product_id,))
# NEVER: f"SELECT * FROM products WHERE product_id = '{product_id}'"
```

---

## SECTION 9 — Academic Rubric Mapping

### Rubric Coverage Summary

| Criterion | Implementation | Evidence File | Status |
|-----------|---------------|---------------|--------|
| **A. Problem Definition** | Real inventory management problem with synthetic dataset | `docs/PROJECT_MASTER_GUIDE.md`, `data_generator/` | ✅ Complete |
| **B. Data Collection** | Synthetic generator + ETL pipeline | `data_generator/__main__.py`, `etl/pipeline.py` | ✅ Complete |
| **C. EDA** | 7 EDA charts in AI/ML Pipeline tab, `notebooks/exploratory_data_analysis.ipynb` | `analytics/reports/`, `artifacts/reports/eda_statistical_summary.json` | ✅ Complete |
| **D. Data Preprocessing** | Cleaning, validation, standardization in ETL | `etl/transform/clean_data.py`, `etl/validate/` | ✅ Complete |
| **E. Feature Engineering** | 48 features with zero-leakage guarantee | `ml/features/feature_pipeline.py`, `artifacts/reports/feature_pipeline_audit.json` | ✅ Complete |
| **F. Model Training** | 3 ML algorithms + 4 baselines | `ml/forecasting/model_trainer.py`, `ml/forecasting/classical_models.py` | ✅ Complete |
| **G. Validation** | Expanding-window temporal CV (3 folds) | `artifacts/experiments/cross_validation_results.csv` | ✅ Complete |
| **H. Hyperparameter Tuning** | Grid/random search, best params saved | `artifacts/experiments/best_hyperparameters.json` | ✅ Complete |
| **I. Model Evaluation** | MAE, RMSE, WAPE, MBE, sMAPE on held-out test | `artifacts/metrics/test_metrics.json` | ✅ Complete |
| **J. Deployment** | Streamlit dashboard with 9 pages | `frontend/app.py` | ✅ Complete |
| **K. Practical Application** | Inventory recommendations, ROP formula | `ml/inventory_decision/replenishment_service.py` | ✅ Complete |
| **L. Testing** | 222 automated tests, 100% pass rate | `tests/` directory | ✅ Complete |
| **M. Security** | PBKDF2, RBAC, parameterized queries, session tokens | `backend/security/` | ✅ Complete |

**What to Demonstrate to Faculty:**
1. Run `streamlit run frontend/app.py` — show all 9 pages loading live
2. Navigate to AI/ML Pipeline → show actual model comparison chart
3. Show Inventory Analytics with ROP calculations
4. Navigate to Invoice Scanner — demonstrate OCR on a sample invoice
5. Open `artifacts/metrics/test_metrics.json` — explain MAE = 1.9538 means model errs by ~2 units/day
6. Run `pytest tests/ -q` — show 222 tests all passing

---

## SECTION 10 — Important Files of the Entire Project

### CRITICAL — Must Understand and Explain

| File Path | Purpose | Important Functions | Inputs | Outputs |
|-----------|---------|---------------------|--------|---------|
| `frontend/app.py` | Main application entry point (1,479 lines) | Streamlit page routing, RBAC check, global date filter | User navigation | Rendered dashboard pages |
| `frontend/data/dashboard_queries.py` | All SQL queries for dashboard data | `get_overall_metrics()`, `get_sales_trend()`, `get_inventory_details()` | Date range filter | pandas DataFrames |
| `frontend/utils/ui_charts.py` | All Plotly chart functions (966 lines) | `plot_sales_trend()`, `plot_stock_vs_reorder()`, `plot_actual_vs_predicted_scatter()` | DataFrames | Plotly Figure objects |
| `ml/features/feature_pipeline.py` | 48-feature engineering (384 lines) | `aggregate_daily_demand()`, `generate_lag_and_rolling_features()`, `generate_calendar_features()` | sales + inventory DataFrames | 7300×48 feature DataFrame |
| `ml/forecasting/model_trainer.py` | ML training orchestration | `generate_expanding_window_cv_folds()`, `perform_temporal_cross_validation()` | Feature dataset | Trained model + metrics |
| `ml/inventory_decision/replenishment_service.py` | ROP & reorder quantity calculation | `calculate_replenishment_recommendations()` | DB tables | inventory_recommendations.csv |
| `backend/security/auth_service.py` | PBKDF2 auth + session management | `hash_password()`, `verify_password()`, `AuthService.authenticate()` | username, password | user dict / session token |
| `backend/security/rbac.py` | Role-permission enforcement | `check_permission()`, `require_permission()` decorator | role, permission | bool / PermissionDeniedError |
| `database/pool.py` | Thread-safe connection pool | `ConnectionPool.get_connection()`, `connection()` context manager | dbname | psycopg.Connection |
| `data_generator/__main__.py` | Synthetic data generation | `main()`, `run_simulation()` | config, seed=42 | 8 CSV files in data/raw/ |

### IMPORTANT — Must Understand the Workflow

| File Path | Purpose |
|-----------|---------|
| `etl/pipeline.py` | ETL orchestration: extract → clean → validate → load to PostgreSQL |
| `database/db_connection.py` | Low-level psycopg connection with .env credential loading |
| `database/local_data.py` | SQLite fallback: loads CSV files into memory when PostgreSQL is unavailable |
| `ml/features/data_extractor.py` | Extracts raw sales + inventory from DB for feature engineering |
| `ml/forecasting/preprocessor.py` | Defines chronological split dates + `ALL_FEATURE_COLUMNS` list |
| `ml/forecasting/baseline_models.py` | 4 deterministic baseline models (Naive, MA7, MA28, Seasonal) |
| `ml/forecasting/classical_models.py` | Scikit-learn pipelines for Ridge, RF, HistGB |
| `ml/forecasting/model_evaluator.py` | MAE, RMSE, WAPE, MBE metric calculations |
| `ml/inventory_decision/forecast_service.py` | Loads trained .joblib model, generates inference predictions |
| `ml/inventory_decision/simulation/engine.py` | Monte Carlo simulation for inventory scenario analysis |
| `ml/monitoring/drift_monitor.py` | PSI + KS test drift detection on live predictions |
| `frontend/utils/ocr_service.py` | Multi-engine OCR: WinOCR → Tesseract → PaddleOCR |
| `frontend/utils/invoice_db.py` | Invoice CRUD + stock update UPSERT (734 lines) |
| `backend/services/pos_ingestion_service.py` | POS CSV/JSON ingestion with SHA-256 dedup + FOR UPDATE locking |
| `backend/services/ceda_client.py` | CEDA Agmarknet API client + offline fallback |

### SUPPORTING — Know the Purpose

| File Path | Purpose |
|-----------|---------|
| `database/backup_service.py` | Cryptographic backup of DB (SHA-256 checksum) |
| `database/health.py` | DB health check (latency, connection test) |
| `ml/registry/model_registry.py` | Tracks model versions with SHA-256 artifact verification |
| `frontend/utils/invoice_parser.py` | Parses raw OCR text into structured line items |
| `frontend/utils/product_matcher.py` | Fuzzy match OCR product names to DB catalog |
| `frontend/utils/image_validator.py` | Invoice image format and size validation |
| `.env` | DB credentials: DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD |
| `docker-compose.yml` | Docker configuration for PostgreSQL 17 container |
| `requirements.txt` | All Python package dependencies |
| `tests/conftest.py` | Pytest fixtures: test DB, test data, teardown |

---

## SECTION 11 — Complete Execution Flow

### 1. Starting the Application
```
$ streamlit run frontend/app.py
```
1. `app.py` line 8-10: Adds project root to `sys.path`
2. Lines 13-31: Imports from `dashboard_queries`, `ui_charts`, invoice utilities
3. Line 34: `importlib.reload(uc)` — forces hot-reload of ui_charts module
4. Line 63: `st.set_page_config()` — sets browser tab title, wide layout
5. Lines 104-112: `check_database_health()` — shows 🟢 PostgreSQL or 🟡 fallback status
6. Lines 117-118: `get_date_range()` — fetches earliest and latest date in DB

### 2. Database Connection Established
1. `get_date_range()` calls `dashboard_queries.py`
2. `dashboard_queries.py` calls `get_connection_context()` from `db_connection.py`
3. `db_connection.py` reads `.env` credentials via `python-dotenv`
4. `psycopg.connect(host, port, dbname, user, password, connect_timeout=3)`
5. If connection fails → `local_data.py` loads CSVs from `data/raw_43/`

### 3. User Opens Dashboard Page
1. User clicks "Sales Analytics" in sidebar
2. `app.py`: `if page == "Sales Analytics":` block executes
3. Calls `get_sales_trend(start_date, end_date)` from `dashboard_queries.py`
4. SQL: `SELECT date, SUM(quantity) as units_sold, SUM(revenue) FROM sales WHERE date BETWEEN %s AND %s GROUP BY date ORDER BY date`
5. Returns DataFrame → passed to `uc.plot_sales_trend(trend_df)`
6. `ui_charts.py`: Plotly Figure rendered with `st.plotly_chart(fig, use_container_width=True)`

### 4. ML Pipeline is Trained
```
$ python -m ml.features.data_extractor      # Extract from PostgreSQL
$ python -m ml.features.feature_pipeline    # Build 48-column dataset
$ python -m ml.forecasting.model_trainer    # CV + selection + refit
```
1. `data_extractor.py` → SQL queries to get sales + inventory
2. `feature_pipeline.py` → `aggregate_daily_demand()` creates 7300-row grid
3. `generate_lag_and_rolling_features()` → shift(1) guarantee, then rolling calcs
4. `preprocessor.py` → chronological split into Train/Val/Test
5. `model_trainer.py` → expanding CV on Train, model selection on Val
6. Final refit on Train+Val → evaluate on Test (once)
7. Save `best_forecasting_model.joblib` to `data/processed/stage11/`

### 5. Demand Forecast Generated
1. `forecast_service.py` loads `best_forecasting_model.joblib`
2. Builds inference feature row for each product using latest available data
3. `pipeline.predict(X_inference)` returns predicted units
4. Predictions fed into `replenishment_service.py`

### 6. Reorder Recommendation Produced
1. `ReplenishmentService.load_data()` — queries inventory, suppliers, purchase orders
2. For each product: calculate `d_mean`, `d_std`, `lead_time_days`
3. Compute: SS = Z × σD × √L, LTD = d_mean × L, ROP = LTD + SS
4. If `inventory_position ≤ ROP` → flag reorder, calculate order quantity
5. Save to `artifacts/reports/inventory_recommendations.csv`
6. Dashboard reads this CSV and displays with `plot_stock_vs_reorder()`

### 7. User Performs Restricted Action (RBAC)
1. User with role "ANALYST" clicks "Approve Invoice" button
2. `app.py` checks: `rbac.check_permission("ANALYST", "APPROVE_INVOICE")`
3. `rbac.py`: `ROLE_ANALYST` → `{VIEW_ANALYTICS, TRIGGER_TRAINING, SYNC_MARKET, EXPORT_DATA}` — APPROVE_INVOICE NOT present
4. Returns `False` → `app.py` shows `st.warning("Access Denied: Insufficient permissions")`
5. No DB write occurs

---

## SECTION 12 — Common Viva Questions

### Q1: What is the project about?
**Short:** A retail demand forecasting and inventory management system using ML.  
**Detail:** We built a complete retail analytics platform. A synthetic dataset of 20 electronics products over 365 days is generated by our own code (seed=42). An ML model (HistGradientBoosting) trained on 48 engineered features predicts daily demand per product. These forecasts drive inventory replenishment recommendations (Reorder Point formula). A 9-page Streamlit dashboard visualizes sales analytics, inventory health, promotions, suppliers, and ML results. The entire system uses PostgreSQL as the primary database with SQLite fallback, PBKDF2 authentication, RBAC authorization, and 222 automated tests.

### Q2: What is your dataset? Where did you get it?
**Answer:** Our dataset is 100% internally generated using our own Python code at `data_generator/__main__.py` with random seed 42. There is no external Kaggle link, government dataset, or public repository. We chose synthetic data because it allows us to control demand patterns, promotions, stockouts, and seasonality precisely for ML experimentation. The generator creates 20 electronics products, 500 customers, 4 suppliers, 18,134 sales transactions, and 7,300 daily inventory records covering 2025-01-01 to 2025-12-31.

### Q3: What ML algorithm did you use and why?
**Answer:** We used `HistGradientBoostingRegressor` from scikit-learn. We selected it over Random Forest and Ridge Regression because:
1. It natively handles missing values (important for lag features in early training rows)
2. Built-in L2 regularization prevents overfitting
3. Gradient boosting builds models sequentially, each correcting the previous model's errors
4. Achieves Test MAE = 1.9538 units (9.11% WAPE) on the held-out test set

### Q4: What is the Reorder Point formula?
**Answer:**  
`SS = Z × σD × √L` (Safety Stock)  
`LTD = d_mean × L` (Lead Time Demand)  
`ROP = LTD + SS` (Reorder Point)  
Where Z=1.645 (95% service level), σD = demand std dev, L = lead time in days.  
Implemented in `ml/inventory_decision/replenishment_service.py` lines 113-120.

### Q5: How does the OCR invoice scanner work?
**Answer:** When a user uploads a supplier invoice image, `ocr_service.py` tries three OCR engines in order: PaddleOCR-VL 1.6 (most accurate), then Windows Media OCR, then Tesseract. The extracted text goes to `invoice_parser.py` which uses regex patterns to extract product names, quantities, and prices. `product_matcher.py` fuzzy-matches extracted names to the product catalog. The user reviews the parsed items, and on approval, `invoice_db.py` runs a PostgreSQL transaction with `SELECT FOR UPDATE` row locking and `ON CONFLICT DO UPDATE` UPSERT to safely update inventory.

### Q6: Why is there Wheat/Rice data in the app?
**Answer:** That is the CEDA Agmarknet market intelligence integration, implemented in Phase 8 as `backend/services/ceda_client.py`. It connects to the Indian government's Agmarknet wholesale price database to fetch commodity prices. This is completely decoupled from our electronics demand forecasting — it's a separate auxiliary feature demonstrating how a business might also monitor raw material or commodity costs. The electronics ML model has no dependency on this data.

### Q7: How do you prevent timing attacks in login?
**Answer:** We use `hmac.compare_digest(computed_key, expected_key)` in `auth_service.py`. Regular string comparison (`==`) short-circuits on the first mismatching character, allowing an attacker to infer the correct hash character by character based on response time. `hmac.compare_digest` always takes the same time regardless of where the mismatch occurs.

### Q8: What does "censored demand" mean?
**Answer:** When a product has zero stock, the sales recorded are zero — but the actual customer demand was non-zero (customers wanted to buy but couldn't). This is called censored demand. Our target variable `demand_units` = `true_demand` from the inventory table, which = `observed_sales + lost_sales`. The `cens_tr` column flags these stockout periods. During ML training, censored observations are masked (not used to train) to avoid teaching the model that "zero stock → zero demand."

---

## SECTION 13 — What Every Team Member Must Know

### 20-Minute Quick Revision Guide

**The 5 Core Numbers to Remember:**
- **20** products, **4** categories, **500** customers, **4** suppliers
- **18,134** sales transactions, **7,300** daily inventory rows, **365** days (2025)
- **48** ML features, **3** train/val/test splits, **3** CV folds
- **Test MAE: 1.9538 units** | WAPE: **9.11%** | RMSE: **2.8789** | R²: **0.88**
- **222 tests**, **100% passing**, **9 dashboard pages**, **5 RBAC roles**

**The 7 Core Files Every Member Must Know:**
1. `frontend/app.py` — entry point, navigation, page rendering
2. `frontend/data/dashboard_queries.py` — all SQL, all data retrieval
3. `ml/features/feature_pipeline.py` — 48-feature engineering, zero-leakage
4. `ml/forecasting/model_trainer.py` — CV, model selection, final training
5. `ml/inventory_decision/replenishment_service.py` — ROP formula
6. `backend/security/auth_service.py` + `rbac.py` — authentication, permissions
7. `data_generator/__main__.py` — dataset creation, seed=42

**The 3 Key Concepts to Explain Fluently:**
1. **Why synthetic data?** Full control over patterns; no privacy issues; reproducible (seed=42)
2. **Why chronological CV?** Prevents future data leakage; mimics real forecasting scenario
3. **Why ROP formula?** Balances cost of holding excess stock vs cost of stockout at 95% service level

**The Architecture in One Sentence:**
> Streamlit frontend (`app.py`) → SQL queries (`dashboard_queries.py`) → PostgreSQL 17 (or CSV fallback) → all powered by an offline ML pipeline that trains `HistGradientBoosting` on 48 engineered features and generates reorder recommendations using the ROP formula.
