# Smart Inventory & Demand Prediction System

## Project Title
Smart Inventory & Demand Prediction System

## Project Purpose
To build an end-to-end Smart Inventory & Demand Prediction System for a simulated e-commerce electronics business.

## Business Problem
Inventory management. The system will help answer:
- What products are selling?
- What is the current inventory?
- Which products are at risk of stockout?
- What demand is expected in the future?
- When should the business consider reordering?
- Approximately how much should be reordered?
- Why does the system recommend a particular inventory action?

## Proposed Solution
A system combining Data Engineering, Data Analytics, Machine Learning, Inventory Decision Support, and Generative AI, operating in a controlled synthetic retail environment.

## Research Question
[Placeholder for future research question]

## Main Objectives
- Simulate an online retail store (electronics).
- Generate synthetic data.
- Build an ETL pipeline into a PostgreSQL database.
- Perform exploratory data analysis and basic dashboarding.
- Implement demand forecasting and inventory decision engines.
- Add an AI assistant to explain recommendations.

## Planned Architecture
See `docs/architecture/system-architecture.md`.

## Technology Stack
- **Web application**: Streamlit + Python (the checked-in app connects directly to PostgreSQL; no React client or FastAPI server is present)
- **Database**: PostgreSQL
- **Data Generation**: Python, Pandas, NumPy
- **ETL**: Python, Pandas, SQL
- **Analytics**: PostgreSQL SQL, Pandas, Plotly
- **Machine Learning**: scikit-learn, XGBoost
- **AI**: Ollama / local open-source LLM
- **Version Control**: Git, GitHub

*(Future possibility: Airflow, Docker, Data Warehouse, Cloud deployment)*

## Development Phases
See `PROJECT_ROADMAP.md`.

## Stage 9: Purchase Invoice Intake & Inventory Stock Update
Stage 9 integrates invoice processing directly with the live PostgreSQL database (`smart_inventory`).
- **Product Reconciliation**: Extracted OCR items match against the existing product catalog with canonical unit checking (`products.stock_unit`).
- **Stale Stock Audit**: When a product's last recorded inventory date exceeds `INVENTORY_STALE_DAYS` (30 days), the shopkeeper is prompted to confirm physical stock before adding new deliveries.
- **Transactional Approval**: Safely locks inventory records, executes daily UPSERTs preserving `opening_stock`, moves document files via a verified copy-and-commit protocol, and archives invoices in `purchase_invoices` and `purchase_invoice_items`.
- **Duplicate Protection**: Dual-tier duplicate protection using SHA-256 binary hash matching and heuristic re-scan warnings based on supplier identity and invoice reference.
- **Live Dashboard**: The Inventory Analytics dashboard immediately reflects approved incoming quantities via a per-product `DISTINCT ON` query.


## IA 50% Milestone
The mini-project must be at least 50% complete before the IA examination. See roadmap for details.

## Current Project Status
**This project is currently under development.** 
Stages 0 through 9 (Project Foundation, Synthetic Retail Environment Design, Synthetic Data Generator, PostgreSQL Database, ETL / Data Pipeline, Analytics, Dashboard, Invoice Scanning Interface, OCR & Invoice Data Extraction, and Invoice Approval & Inventory Stock Update) are fully **completed**.
See `PROJECT_STATUS.md` for exact tracking.

## Future Scope
Advanced engineering and cloud deployment (Docker, Airflow, Data Warehouse).

## Run locally on Windows

The checked-in application is a Streamlit dashboard that queries PostgreSQL directly. It does not currently expose a separate HTTP backend/API. Start it from PowerShell in the project root:

```powershell
py -3.13 -m venv .venv_local
.\.venv_local\Scripts\python.exe -m pip install --upgrade pip
.\.venv_local\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and the actual local `DB_PASSWORD`. Do not commit `.env`. PostgreSQL must be installed and running. Initialize the database using the included synthetic dataset (choose the desired dataset directory):

```powershell
.\.venv_local\Scripts\python.exe database/load/load_raw_data.py --data-dir data/raw_43
```

The base loader creates the database and applies `database/schema/schema.sql`. Invoice scanning requires the Stage 9 migration, which can be applied after the base schema using `psql`:

```powershell
psql -h localhost -U postgres -d smart_inventory -f database/migrations/stage9_invoice_tables.sql
```

Then launch the full checked-in web application with one command:

```powershell
.\run_local.ps1
```

Open <http://localhost:5173>. There is no separate backend URL; database connectivity is configured through `.env`. Invoice OCR uses available local engines (Windows OCR, Tesseract, or the optional isolated PaddleOCR worker). Tesseract and PaddleOCR are optional and require their own local installations/environments; no external API key is required by the checked-in application.

If PostgreSQL is temporarily unavailable, the read-only dashboards and Stage 10/11 ML workflows can use the bundled CSV dataset selected by `DATA_DIR` (defaults to `data/raw_43`). Invoice approval and other PostgreSQL writes require the database. The **AI/ML Pipeline** page provides controls for Stage 10 features, Stage 11 model training/evaluation, next-day forecasts, and the saved Stage 13 inventory-policy simulation.
