# SmartInventoryDemandPrediction — Setup, Execution & Troubleshooting Guide

## 1. System Requirements & Prerequisites

- **Operating System:** Windows 10/11, macOS, or Linux (Ubuntu 20.04+).
- **Python Version:** Python `3.10`, `3.11`, `3.12`, or `3.13` (64-bit).
- **Database Engine (Optional for Demo):** PostgreSQL `16`, `17`, or `18`. *(Note: If PostgreSQL is not installed, the platform automatically runs in complete **Offline Fallback Mode**).*
- **Hardware Minimum:** 4 GB RAM, 2 CPU Cores, 2 GB free disk space.

---

## 2. Step-by-Step Local Setup (Windows PowerShell)

### Step 1: Create Virtual Environment
```powershell
# Open PowerShell in the project root directory
cd SmartInventoryDemandPrediction

# Create Python virtual environment
py -3.13 -m venv .venv

# Activate environment
.\.venv\Scripts\Activate.ps1

# Upgrade pip
python -m pip install --upgrade pip
```

### Step 2: Install Dependencies
```powershell
python -m pip install -r requirements.txt
```

### Step 3: Configure Environment Variables
```powershell
Copy-Item .env.example .env
```
Open `.env` in any text editor. If running with a local PostgreSQL server, configure:
```ini
DB_HOST=localhost
DB_PORT=5432
DB_NAME=smart_inventory
DB_USER=postgres
DB_PASSWORD=your_actual_password_here
DATA_DIR=data/raw_43
```
*(If running without PostgreSQL, leave `.env` as default. The system will detect that the database is offline and activate the local SQLite/CSV fallback).*

### Step 4: (Optional) Initialize PostgreSQL Database
If you have a local PostgreSQL instance running:
```powershell
# 1. Create database and load base synthetic retail tables
python database/load/load_raw_data.py --data-dir data/raw_43

# 2. Apply Invoice Intake migration schema
psql -h localhost -U postgres -d smart_inventory -f database/migrations/stage9_invoice_tables.sql

# 3. Apply POS & Market tables migration schema
psql -h localhost -U postgres -d smart_inventory -f database/migrations/stage15_market_and_pos_tables.sql
```

### Step 5: (Optional) Re-train Machine Learning Model
The repository already includes the pre-trained, SHA-256 verified production model artifact (`artifacts/models/HistGradientBoostingRegressor_v1.0.0.joblib`). If you wish to retrain it from scratch:
```powershell
python -m ml.forecasting.model_trainer
```

### Step 6: Launch Application
Run the automated Windows PowerShell startup script:
```powershell
.\run_local.ps1
```
Or execute directly with Streamlit:
```powershell
streamlit run frontend/app.py --server.port 5173
```
Open your browser to: **`http://localhost:5173`** (or `http://localhost:8501`).

---

## 3. Docker Deployment (Single-Command Stack)

To launch the entire platform (PostgreSQL + Streamlit Dashboard) in isolated Docker containers:

```bash
docker-compose up --build
```
- Access the web interface at: **`http://localhost:8501`**.
- Database records are stored persistently inside the named Docker volume `postgres_data`.
- To stop the containers: `docker-compose down`.

---

## 4. Running the Automated Test Suite

Run the full automated test suite containing 222 tests:

```powershell
pytest tests/ -v
```

Expected result:
```text
======================== 222 passed in ~45s ========================
```

To run individual subsystem test suites:
- **Dashboard & UI Tests:** `pytest tests/dashboard/ -v` (68 tests)
- **ML Feature & Leakage Tests:** `pytest tests/ml/ -v` (85 tests)
- **Backend Services & Security Tests:** `pytest tests/backend/ -v` (69 tests)

To execute the production health diagnostic check:
```powershell
python scripts/health_check.py
```
Expected output:
```text
Overall Status: [HEALTHY]
[Database] Status: HEALTHY
[Model Registry] Status: HEALTHY
[Storage Directories] Status: HEALTHY
```

---

## 5. Troubleshooting & Common Issues

### Issue 1: `NameError: name 'json' is not defined`
- **Cause:** Visiting the Inventory Analytics page before the ML page when `import json` was placed lower in the file.
- **Solution:** Fixed in commit `03e08a0` by moving `import json` to top-level line 3 of `frontend/app.py`. Refresh browser tab (`R` key).

### Issue 2: `KeyError: 'current_stock'` or `KeyError: 'mae'`
- **Cause:** Running an older in-memory version of `ui_charts.py` where columns were named `on_hand_stock` or `cv_mae_mean`.
- **Solution:** Stop the Streamlit server (`Ctrl+C`) in your terminal and relaunch using `.\run_local.ps1`. The code now features `importlib.reload(uc)` and automated column mapping fallbacks.

### Issue 3: `psycopg.OperationalError: connection to server at "localhost", port 5432 failed`
- **Cause:** PostgreSQL is not installed or the PostgreSQL Windows service is stopped.
- **Solution:** No action needed! The platform automatically detects the database connection failure and activates **Offline Fallback Mode**, serving all analytical queries from bundled CSVs (`data/raw_43/`). You can demonstrate all dashboard pages, ML evaluations, and charts offline.

### Issue 4: `ModuleNotFoundError: No module named 'frontend'`
- **Cause:** Running python scripts from inside a subdirectory rather than the project root.
- **Solution:** Always run commands from the project root (`SmartInventoryDemandPrediction`), or ensure `.venv` is activated.
