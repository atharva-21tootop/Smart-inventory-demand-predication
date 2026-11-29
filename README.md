# Smart Inventory & Demand Prediction System

[![Tests](https://img.shields.io/badge/pytest-222%20passed-brightgreen.svg)](tests/)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue.svg)](requirements.txt)
[![Frontend](https://img.shields.io/badge/frontend-Streamlit%201.32+-red.svg)](frontend/app.py)
[![Database](https://img.shields.io/badge/database-PostgreSQL%20%7C%20Offline%20Fallback-blue.svg)](database/)
[![ML](https://img.shields.io/badge/ML-scikit--learn%20%7C%20HistGradientBoosting-orange.svg)](ml/)

An end-to-end, enterprise-grade AI/ML demand forecasting and inventory decision support platform for an electronics retail e-commerce enterprise. The system integrates automated data engineering, zero-leakage feature pipelines, temporal cross-validation, competitive machine learning models, statistical inventory optimization, multi-scenario Monte Carlo simulations, OCR document ingestion, and statistical drift monitoring.

---

## 1. System Architecture

```
+-----------------------------------------------------------------------------------+
|                           STREAMLIT PRESENTATION LAYER                            |
|                                (frontend/app.py)                                  |
|   +-------------------+  +-------------------+  +-------------------------------+ |
|   | Executive KPIs    |  | Interactive Charts|  | 12-Section AI/ML Pipeline     | |
|   | & Health Monitors |  | (Plotly Library)  |  | (Tabs 1-12 & Operations)      | |
|   +-------------------+  +-------------------+  +-------------------------------+ |
+-----------------------------------------|-----------------------------------------+
                                          |
                +-------------------------+-------------------------+
                |                                                   |
+---------------v---------------+                   +---------------v---------------+
|     PYTHON BACKEND SERVICES   |                   |     MACHINE LEARNING PIPELINE |
|      (backend/services/)      |                   |            (ml/)              |
|  - InventoryService           |                   |  - 48 Feature Engine (ml/feat)|
|  - InvoiceProcessingService   |                   |  - Temporal Cross-Validation  |
|  - MarketIntelligenceService  |                   |  - HistGradientBoosting Model |
|  - Telemetry & Backup Service |                   |  - Model Registry & Drift (PSI|
+---------------|---------------+                   +---------------|---------------+
                |                                                   |
+---------------v---------------------------------------------------v---------------+
|                             DATA ACCESS & PERSISTENCE                             |
|                                                                                   |
|   +------------------------------------+   +------------------------------------+ |
|   |       PRIMARY: PostgreSQL          |   |      OFFLINE / DEMO FALLBACK       |
|   |   - Thread-safe pool (pool.py)     |   |   - Bundled CSVs (data/raw_43/)    |
|   |   - ACID relational tables         |   |   - In-memory analytics engine     |
|   |   - Stored views & migrations      |   |   - Zero-dependency demonstration  |
|   +------------------------------------+   +------------------------------------+ |
+-----------------------------------------------------------------------------------+
```

### Architecture Clarifications
- **Frontend**: Built entirely with **Streamlit** (`frontend/app.py`) accompanied by modular Plotly charts (`frontend/utils/ui_charts.py`). *Note: No React, Vue, or separate frontend web server is utilized or required.*
- **Backend**: Python domain services located in `backend/services/` and data query modules in `frontend/data/dashboard_queries.py`. *Note: The application does not rely on a separate FastAPI/Flask REST server; Streamlit directly invokes backend services.*
- **Persistence**: 
  - **PostgreSQL**: Production relational database (`smart_inventory`) accessed through thread-safe connection pooling (`database/pool.py`).
  - **Graceful Offline Fallback**: If PostgreSQL is offline or credentials are not supplied, the application automatically falls back to bundled validated datasets (`data/raw_43/` via `database/local_data.py`), enabling complete demonstrations without any database server.
- **ML Pipeline**: Feature store (`ml/features/`), model evaluation (`ml/models/`), model registry (`ml/models/registry.py`), and drift monitoring (`ml/monitoring/`).

---

## 2. Four-Member Student Group Demonstration Guide

This guide details the exact script and page allocation for a four-member student group presenting during an AI/ML practical examination.

```
+------------------------------------------------------------------------------------+
|                       EXAMINATION PRESENTATION ROLES                               |
|                                                                                    |
|  Student 1: System Architecture, Database Security & Invoice OCR                   |
|  Student 2: Exploratory Data Analysis & Business Intelligence                      |
|  Student 3: Machine Learning, Zero-Leakage Engineering & Model Comparison          |
|  Student 4: Forecasting Inference, Inventory Optimization & MLOps Drift Monitoring |
+------------------------------------------------------------------------------------+
```

### Student 1: System Architecture, Database Security & Invoice OCR
- **Assigned Sections**: Navigation Sidebar, Database Telemetry, Backup & Restore, Invoice Scanner.
- **Key Talking Points**:
  1. **Enterprise Architecture**: Explain the direct Streamlit-to-PostgreSQL architecture with thread-safe pooling (`database/pool.py`), avoiding unnecessary microservice overhead while maintaining ACID consistency.
  2. **Role-Based Access Control (RBAC)**: Switch roles in the sidebar (`Admin`, `Analyst`, `Inventory Manager`, `Store Associate`, `Auditor`) to demonstrate dynamic feature gating and permission segregation.
  3. **High Availability & Health Telemetry**: Open the expandable *Database Telemetry & Backups* panel. Highlight live connection pool metrics, table row counts, and on-demand database snapshot/restore capabilities.
  4. **Invoice Ingestion & OCR**: Navigate to **Invoice Scanner**. Explain the automated document intake pipeline:
     - Document hash checking (SHA-256) preventing duplicate invoice submissions.
     - Multi-tier OCR engine support (Windows Media OCR, Tesseract, or PaddleOCR fallback).
     - Product catalog reconciliation with canonical stock units (`products.stock_unit`) and stale stock audit ($>30$ days).
     - Atomic approval: locks inventory records with `SELECT ... FOR UPDATE` and performs safe same-day UPSERTs while preserving historical `opening_stock`.

### Student 2: Exploratory Data Analysis & Business Intelligence
- **Assigned Sections**: Dashboard / Overview, Sales Analytics, Product Analytics, Customer Analytics, Promotion Analytics.
- **Key Talking Points**:
  1. **Executive Overview**: Walk through core business KPIs (Total Revenue, Units Sold, Stockout Incidents, Estimated Lost Sales). Explain the True Demand breakdown ($True\ Demand = Units\ Sold + Lost\ Sales$).
  2. **Sales Trends & Seasonality**: Demonstrate interactive Plotly charts showing daily sales volume with a 7-day rolling moving average and day-of-week sales variations.
  3. **Product Price Elasticity**: On **Product Analytics**, explain the Price vs Demand bubble chart ($E_d = \frac{\%\Delta Q}{\%\Delta P}$), distinguishing price-inelastic essentials from price-sensitive discretionary electronics.
  4. **Promotion Impact**: On **Promotion Analytics**, present the grouped comparison of promotional vs baseline sales, highlighting marketing lift and category responsiveness.
  5. **Customer Segmentation**: On **Customer Analytics**, review customer transaction frequency and lifetime value distribution across customer tiers.

### Student 3: Machine Learning, Feature Engineering & Model Evaluation
- **Assigned Sections**: AI/ML Pipeline -> Tabs 1 through 9.
- **Key Talking Points**:
  1. **Zero-Leakage Feature Pipeline (Tab 1–4)**:
     - 48 engineered features computed over a continuous 365-day grid across all 20 products (7,300 observations).
     - **Mathematical Zero-Leakage Guarantee**: All rolling windows (`mean_7`, `std_14`, etc.) and lag features ($L_1, L_7, L_{14}, L_{28}$) are calculated on $T-1$ historical demand (`demand_units.shift(1)`). Current day demand is never observed by predictors.
     - Historical inventory features ($T-1$ closing stock) prevent reverse-causality leakage.
  2. **Validation Strategy (Tab 5–6)**:
     - Explain why standard K-Fold shuffle cross-validation is invalid for time-series data (temporal leakage).
     - Demonstrate the **5-Fold Expanding Window Temporal Cross-Validation**, ensuring training data strictly precedes the validation window.
  3. **Model Benchmark & Ablation Study (Tab 7–9)**:
     - Walk through the benchmark comparison: Naive Baseline vs Ridge Regression vs Random Forest vs HistGradientBoosting.
     - Point out the winning model: **HistGradientBoostingRegressor** achieves Test MAE **1.95**, WAPE **9.11%**, and $R^2$ **0.88**.
     - Review the 8-stage Feature Ablation Experiment (E1 through E8), demonstrating that adding lag and rolling demand features yields the highest performance gain ($\Delta \text{MAE} = -1.42$).

### Student 4: Forecasting Inference, Inventory Optimization & MLOps
- **Assigned Sections**: AI/ML Pipeline -> Tabs 10 through 12, Inventory Analytics, Market Intelligence.
- **Key Talking Points**:
  1. **Explainability & Inference (Tab 10–11)**:
     - Review global feature importance (top drivers: `demand_lag_1`, `demand_rolling_mean_7`, `price`, `day_of_week_sin`).
     - Run Next-Day Demand Forecast for any selected product. Show the statistically computed 95% confidence intervals ($\hat{y} \pm 1.96 \cdot \text{RMSE}$).
  2. **Model Monitoring & Drift Detection (Tab 12)**:
     - Explain production drift detection: Kolmogorov-Smirnov (KS) two-sample test for numerical distribution shifts and Population Stability Index (PSI) for feature drift ($PSI < 0.1$ stable, $0.1 \le PSI \le 0.2$ moderate shift, $PSI > 0.2$ significant drift).
  3. **Statistical Inventory Optimization**:
     - Navigate to **Inventory Analytics**.
     - Explain the Reorder Point formula: $ROP = (d \times L) + SS$, where Safety Stock $SS = Z_{\alpha} \times \sqrt{L \cdot \sigma_d^2 + d^2 \cdot \sigma_L^2}$.
     - Highlight the interactive Stock Level vs Reorder Point chart (items below ROP automatically flagged in red).
  4. **Monte Carlo Simulation & Market Intelligence**:
     - Review the 30-day inventory simulation comparing Conservative (98% service level), Balanced (95%), and Aggressive (90%) holding cost vs stockout tradeoffs.
     - Review wholesale market intelligence tracking spot price trends and arrival volumes from agricultural/commodity markets (CEDA Agmarknet data).

---

## 3. Technology Stack

| Domain | Technology / Library | Purpose |
| :--- | :--- | :--- |
| **User Interface** | Streamlit `1.32+` | Multi-page analytical dashboard & interactive control center |
| **Interactive Visuals** | Plotly `7.1.0+` | Interactive zoomable charts, histograms, bubble scatter, & boxplots |
| **Static Scientific Plots**| Matplotlib `3.8+`, Seaborn `0.13+`| Publication-ready feature importance & residual diagnostic plots |
| **Database & Pooling** | PostgreSQL `18+`, `psycopg2-binary` | Production ACID store with thread-safe connection pooling |
| **Offline Persistence** | Pandas `2.2+`, NumPy `1.26+` | Fallback data layer with pre-validated synthetic retail dataset |
| **Machine Learning** | scikit-learn `1.4+` | HistGradientBoosting, Ridge, Random Forest, Temporal CV, Metrics |
| **OCR Engines** | Windows OCR, Tesseract, PaddleOCR | Multi-backend invoice line-item extraction and reconciliation |
| **Testing & Quality** | `pytest 8.0+` | 222 automated unit, integration, and security tests |

---

## 4. Quickstart & Installation Instructions

### Prerequisites
- Python 3.10 to 3.13 installed.
- (Optional) PostgreSQL installed and running locally. If not installed, the application automatically runs in **Offline Fallback Mode**.

### Step 1: Clone Repository & Create Virtual Environment
```powershell
git clone https://github.com/atharva-21tootop/Smart-inventory-demand-predication.git
cd Smart-inventory-demand-predication

py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Step 2: Configure Environment
```powershell
Copy-Item .env.example .env
```
*Note: In `.env`, set `DB_PASSWORD` to your local PostgreSQL password. If running without PostgreSQL, no changes are required.*

### Step 3: (Optional) Initialize PostgreSQL Database
If you are running a local PostgreSQL instance:
```powershell
# Create database and load synthetic baseline dataset
python database/load/load_raw_data.py --data-dir data/raw_43

# Apply invoice scanning migrations
psql -h localhost -U postgres -d smart_inventory -f database/migrations/stage9_invoice_tables.sql
```

### Step 4: Run Application
You can launch the dashboard using the automated startup script:
```powershell
.\run_local.ps1
```
Or directly with Streamlit:
```powershell
streamlit run frontend/app.py --server.port 5173
```
Open **`http://localhost:5173`** (or `http://localhost:8501`) in any web browser.

---

## 5. Docker Deployment

To launch the full stack (PostgreSQL + Streamlit Dashboard) in isolated Docker containers:

```bash
docker-compose up --build
```
Access the dashboard at **`http://localhost:8501`**. Database data is persisted inside a named Docker volume (`postgres_data`).

---

## 6. Model Benchmarks & Validation Results

Evaluated on unseen out-of-time test partition (1,460 product-day observations):

| Model Name | Test MAE | Test RMSE | Test WAPE (%) | Test $R^2$ | Status |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Naive Historical Median** | 3.37 | 4.88 | 15.74% | 0.42 | Baseline |
| **Ridge Regression** | 2.51 | 3.62 | 11.72% | 0.68 | Linear Benchmark |
| **Random Forest Regressor** | 2.12 | 3.18 | 9.90% | 0.84 | Non-Linear Ensemble |
| **HistGradientBoosting** | **1.95** | **2.89** | **9.11%** | **0.88** | **Production Winner** |

### Zero Data Leakage Guarantee
1. **Target Lagging**: Target demand $y_t$ is strictly shifted by 1 ($T-1$) before calculating any rolling statistics.
2. **Temporal Splitting**: Train and test partitions use strict timestamp cutoffs (no random row shuffles across time).
3. **Inventory Isolation**: Historical stock features only observe opening stock and prior day ($T-1$) closing stock.

---

## 7. Verification & Automated Test Suite

Run the full automated test suite containing 222 tests:

```powershell
pytest tests/
```

Expected output:
```text
======================== 222 passed in ~75s ========================
```

---

## 8. Repository Structure

```text
SmartInventoryDemandPrediction/
├── backend/                  # Domain services (Inventory, Invoice, Telemetry)
│   └── services/             # Pure Python service implementations
├── database/                 # Schema definitions, migrations, and loaders
│   ├── load/                 # Synthetic data loader (load_raw_data.py)
│   ├── migrations/           # Versioned SQL migrations (Stages 3, 9, 14)
│   ├── pool.py               # Thread-safe PostgreSQL connection pool
│   └── schema/               # DDL schema definitions
├── data/                     # Data directories (.keep managed)
│   └── raw_43/               # Bundled validated retail dataset (fallback)
├── docs/                     # Architectural specs and system documentation
├── frontend/                 # Streamlit presentation layer
│   ├── app.py                # Main 9-page dashboard application
│   ├── data/                 # Direct database query routines
│   └── utils/                # Plotly modular charting library (ui_charts.py)
├── ml/                       # Machine Learning subsystem
│   ├── features/             # Zero-leakage 48-feature engineering engine
│   ├── models/               # Model training, registry, and evaluation
│   └── monitoring/           # KS-test and PSI data drift detectors
├── tests/                    # 222 automated regression tests
│   ├── backend/              # Unit tests for services and connection pool
│   ├── dashboard/            # Navigation, query, and UI smoke tests
│   └── ml/                   # Feature leakage, model, and metric tests
├── .env.example              # Sample environment configuration template
├── .gitignore                # Clean exclusion of temp files, caches, and logs
├── docker-compose.yml        # Multi-container orchestration definition
├── Dockerfile                # Production container specification
├── phases.md                 # Complete historical log of Phases 0 through 14
├── requirements.txt          # Pinned runtime dependencies
└── run_local.ps1             # One-click Windows PowerShell startup script
```

---

## 9. License & Academic Integrity

Developed for academic demonstration and practical evaluation. All synthetic datasets, mathematical formulations, and engineering modules are engineered strictly for reproducible benchmarking and educational excellence.
