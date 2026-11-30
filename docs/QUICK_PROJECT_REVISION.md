# SmartInventoryDemandPrediction — 20-Minute Quick Project Revision Guide

*Designed for rapid review before project viva, lab evaluation, or technical presentation.*

---

## 1. The 60-Second Elevator Pitch
"SmartInventoryDemandPrediction is an end-to-end retail demand forecasting and inventory replenishment platform for consumer electronics. Instead of using static heuristic reorder points, it uses a zero-leakage machine learning pipeline (48 features, HistGradientBoostingRegressor) to predict next-day SKU demand with a 9.11% WAPE. The system directly translates forecasts into statistical safety stock and reorder points ($ROP = d \cdot L + SS$), buffers against supplier lead-time variance, simulates replenishment policies across 30-day Monte Carlo horizons, ingests POS transactions with deadlock-free row locks, processes supplier invoices via OCR, and provides role-based business analytics via an interactive Streamlit dashboard."

---

## 2. Core Numbers & Metrics Cheat Sheet (MEMORIZE THESE)

| Metric / Dimension | Exact Value | Context / Meaning |
| :--- | :--- | :--- |
| **Catalog Products** | **20 SKUs** | Across 4 categories (Audio, Accessories, Monitors, Storage) |
| **Historical Calendar** | **365 continuous days** | `2025-01-01` to `2025-12-31` |
| **Inventory Snapshots** | **7,300 rows** | $20 \text{ products} \times 365 \text{ days}$ |
| **Sales Transactions** | **18,152 rows** | Realized sales across 500 customers |
| **Feature Store Size** | **48 features** | Lags (1, 7, 14, 28), Rolling Means/Stds, Cyclical sin/cos, Pricing |
| **Cross-Validation** | **5-Fold Expanding Window** | Chronological temporal splits (NO random shuffle) |
| **Winning Model** | **HistGradientBoosting** | Captures non-linear promotion and day-of-week interactions |
| **Test Holdout Window** | **Final 45 days** | 918 observations (`2025-11-16` to `2025-12-31`) |
| **Test MAE** | **1.95 units** | Average error is under 2 physical units |
| **Test WAPE** | **9.11%** | Benchmark WAPE is $< 10\%$ (Exceeds industry standard) |
| **Test RMSE** | **2.88 units** | Penalizes larger occasional forecast misses |
| **Test $R^2$** | **0.88** | Explains 88% of demand variance |
| **Mean Bias Error (MBE)**| **+0.039 units** | Nearly zero bias (model neither under- nor over-predicts) |
| **Automated Tests** | **222 / 222 passed** | 100% pass rate in `pytest tests/` |

---

## 3. High-Frequency Faculty Questions & Golden Answers

### Q1: "Where did you get your dataset?"
**Answer:** "The core retail catalog and transaction data is an internally generated synthetic dataset produced by our stochastic retail simulator ([data_generator/__main__.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/data_generator/__main__.py), `seed=42`). It is **not** from Kaggle. We generated it to overcome real-world privacy NDAs and to model stockout-censored true demand."

### Q2: "How do you prove you have zero data leakage?"
**Answer:** "All historical lags ($L_1, L_7, L_{14}, L_{28}$) and rolling window statistics are computed on target demand shifted by 1 day (`df['demand_units'].shift(1)`). Day $T$ demand is never present in input matrix $X_T$. Furthermore, we forbid today's closing stock because it algebraically contains today's sales."

### Q3: "What is your safety stock and reorder point formula?"
**Answer:**
$$ROP = (d \times L) + SS$$
$$SS = Z_{\alpha} \times \sqrt{L \cdot \sigma_d^2 + d^2 \cdot \sigma_L^2}$$
"Where $d$ is daily forecast demand, $L$ is lead time, $\sigma_d$ is demand standard deviation, and $\sigma_L$ is supplier delivery delay standard deviation ($Z_{0.95} = 1.645$)."

### Q4: "What happens if PostgreSQL goes down during your demo?"
**Answer:** "The application will not crash. [frontend/data/dashboard_queries.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/frontend/data/dashboard_queries.py) detects the socket failure and immediately activates the local SQLite/CSV fallback ([database/local_data.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/database/local_data.py)), loading bundled data from `data/raw_43/`."

### Q5: "How do you prevent deadlocks during concurrent POS checkouts?"
**Answer:** "In [backend/services/pos_ingestion_service.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/backend/services/pos_ingestion_service.py), we sort all product IDs in the cart in strict alphabetical order before executing `SELECT ... FOR UPDATE` row locks. This enforces a global lock hierarchy and eliminates cyclic lock waits."

### Q6: "Why are Wheat and agricultural commodities in this project?"
**Answer:** "CEDA Agmarknet is an external macroeconomic market intelligence module built in Phase 8. It demonstrates live REST API integration, rate-limit backoff (HTTP 429), and wholesale price volatility tracking. It is housed under the Operations Center expander and is completely decoupled from our consumer electronics models."

---

## 4. Quick Architecture Diagram

```
[Browser / User]
       |
       v
[Streamlit Frontend (app.py) + Plotly (ui_charts.py)]
       |
       +-------------------------------+-------------------------------+
       |                               |                               |
       v                               v                               v
[Domain Services]             [ML Subsystem]                  [Database Layer]
- POS Ingestion               - 48-Feature Store              - Thread-safe Pool (pool.py)
- Invoice OCR & DB            - HistGradientBoosting          - PostgreSQL (Primary)
- CEDA Market Intel           - Replenishment Service (ROP)   - SQLite / CSV (Fallback)
- Auth & RBAC (PBKDF2)        - Monte Carlo Simulation        - Backups (SHA-256)
```

---

## 5. Demonstration Checklist Before You Present
1. Ensure virtual environment is activated: `.\.venv\Scripts\Activate.ps1`.
2. Launch dashboard: `.\run_local.ps1` (or `streamlit run frontend/app.py --server.port 5173`).
3. Verify page opens cleanly at `http://localhost:5173`.
4. Run automated test suite to show examiners: `pytest tests/ -q` (Expect `222 passed in ~45s`).
5. Run health check script: `python scripts/health_check.py` (Expect `Overall Status: [HEALTHY]`).
