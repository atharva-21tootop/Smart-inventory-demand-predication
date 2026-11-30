# SmartInventoryDemandPrediction — Viva & Code Defence Master Guide

This guide prepares the four team members for technical questioning, code reviews, and viva examinations. Answers include both a **concise 15-second response** for immediate clarity and an **in-depth technical explanation** citing exact repository files.

---

## 1. Product & Architecture Questions

### Q1: What real-world problem does this project solve?
- **Quick Viva Answer:** It solves retail demand uncertainty and inventory mismanagement—specifically preventing lost sales caused by stockouts while eliminating excess holding costs caused by overstocking.
- **Detailed Defence:** In retail electronics, customer demand fluctuates with promotions, day-of-week seasonality, and price elasticity. Standard retailers use static heuristic thresholds (e.g., reorder when stock drops below 50). Our platform applies machine learning to predict next-day SKU demand and dynamically computes statistical safety stock and reorder points based on both demand variance ($\sigma_d$) and supplier lead-time variance ($\sigma_L$).
- **File Reference:** [ml/inventory_decision/replenishment_service.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/ml/inventory_decision/replenishment_service.py)

### Q2: What makes this system different from a basic CRUD inventory app?
- **Quick Viva Answer:** A CRUD app only records past stock and sales; our system predicts future demand, accounts for stockout-censored demand, optimizes reorder points, simulates multi-scenario replenishment policies, and processes vendor invoices via OCR.
- **Detailed Defence:** A standard CRUD inventory app answers *"What is current stock?"*. Our system answers:
  1. *"What will demand be tomorrow?"* (HistGradientBoosting forecast with 95% confidence intervals).
  2. *"How much true demand was lost during stockouts?"* (True demand restoration).
  3. *"When and how much should we reorder?"* (Service-level safety stock calculation).
  4. *"What happens if lead times increase by +50%?"* (30-day Monte Carlo simulation).
- **File Reference:** [ml/inventory_decision/simulation/engine.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/ml/inventory_decision/simulation/engine.py)

---

## 2. Dataset & Data Provenance Questions

### Q3: Where did you get your dataset from? Is it from Kaggle?
- **Quick Viva Answer:** No, it is not from Kaggle. The retail sales and inventory data is an internally generated synthetic dataset created using our stochastic retail simulator.
- **Detailed Defence:** Real retail transaction datasets are heavily protected by NDAs and GDPR/PII privacy laws. Furthermore, real POS datasets censor lost demand (unfulfilled orders during stockouts are never recorded). We built [data_generator/__main__.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/data_generator/__main__.py) with seed 42 to generate a continuous 365-day calendar grid across 20 electronics SKUs (7,300 inventory snapshots, 18,152 transaction rows), explicitly modeling price elasticity, promotion lift, and stockout lost sales.
- **File Reference:** [data_generator/__main__.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/data_generator/__main__.py), [docs/DATASET_AND_DATA_PROVENANCE.md](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/docs/DATASET_AND_DATA_PROVENANCE.md)

### Q4: Why are agricultural commodities (Wheat, Rice, etc.) in an electronics project?
- **Quick Viva Answer:** CEDA Agmarknet is an external macroeconomic market intelligence module integrated in Phase 8 to demonstrate live REST API ingestion, rate-limit backoff, and wholesale price volatility tracking.
- **Detailed Defence:** In Phase 8, we integrated the Centre for Economic Data and Analysis (CEDA) API at Ashoka University. It is housed under the "Operations & Integration Center" expander to demonstrate how an enterprise system can ingest external market data, handle HTTP 429 rate limits, and compute price volatility (Coefficient of Variation) alongside core retail operations. It is completely decoupled from the electronics demand model.
- **File Reference:** [backend/services/ceda_client.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/backend/services/ceda_client.py)

---

## 3. Machine Learning & Forecasting Questions

### Q5: Why is this framed as a regression problem rather than classification?
- **Quick Viva Answer:** Because demand is an unconstrained physical continuous quantity (number of units), requiring precise quantitative volume predictions for inventory purchasing.
- **Detailed Defence:** Classification (e.g., predicting "High/Medium/Low Demand") cannot calculate economic order quantities. To compute Reorder Point ($ROP = d \cdot L + SS$) and monetary procurement budgets, the inventory engine requires a scalar estimate of units sold ($\hat{y}_{t+1} \in \mathbb{R}^+$).
- **File Reference:** [ml/forecasting/model_trainer.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/ml/forecasting/model_trainer.py)

### Q6: How do you mathematically guarantee that your features have zero data leakage?
- **Quick Viva Answer:** All historical lags and rolling window statistics are computed strictly on $T-1$ shifted demand (`shift(1)`), meaning day $T$ demand is never observed by predictors.
- **Detailed Defence:** In `ml/features/feature_pipeline.py`, every rolling statistic is calculated using `df['demand_units'].shift(1).rolling(window=w)`. This ensures closed-left intervals where $y_t$ is excluded. Furthermore, for inventory precedence, only prior day closing stock ($\text{closing\_stock}_{t-1}$) is permitted; today's closing stock is strictly excluded because it algebraically contains today's sales.
- **File Reference:** [ml/features/feature_pipeline.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/ml/features/feature_pipeline.py)

### Q7: Why did HistGradientBoostingRegressor beat Ridge Regression and Random Forest?
- **Quick Viva Answer:** It captures non-linear feature interactions (such as promotional discount interactions with weekend seasonality) while utilizing histogram binning to prevent overfitting on continuous time series.
- **Detailed Defence:** Ridge regression assumes linear additivity and fails to model threshold effects (e.g., discounts below 10% having zero lift, but discounts above 20% doubling sales). Random forest captures non-linearities but builds deep unbinned trees (Test MAE 2.12). HistGradientBoosting bins continuous features into 256 integer bins, applies $L_2$ regularization, and iteratively minimizes Poisson/squared loss, achieving Test MAE **1.95 units** and WAPE **9.11%**.
- **File Reference:** [ml/forecasting/model_trainer.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/ml/forecasting/model_trainer.py), [artifacts/metrics/model_comparison.csv](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/artifacts/metrics/model_comparison.csv)

### Q8: Why did you use expanding window cross-validation instead of standard K-Fold shuffle?
- **Quick Viva Answer:** Standard K-Fold randomly shuffles records across time, allowing the model to predict past demand using future training records, which causes severe temporal look-ahead leakage.
- **Detailed Defence:** Time-series data violates the Independent and Identically Distributed (i.i.d.) assumption due to autocorrelation. We implemented a 5-Fold Expanding Window Cross-Validation where the training set strictly precedes the validation window in chronological order.
- **File Reference:** [ml/experiments/experiment_runner.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/ml/experiments/experiment_runner.py)

---

## 4. Code & Software Engineering Questions

### Q9: Which file starts the application and how does it navigate?
- **Quick Viva Answer:** `frontend/app.py` is the entry point. It reads a sidebar selectbox and executes the matching page block using Streamlit conditional rendering.
- **Detailed Defence:** Streamlit does not use client-side URL routing. In `frontend/app.py`, a list of 9 page names is rendered in `st.sidebar.selectbox`. When the user selects a page, Streamlit re-runs the script and executes the corresponding `elif page == "..."` block.
- **File Reference:** [frontend/app.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/frontend/app.py#L90-L115)

### Q10: How does the application connect to the database without leaking connections?
- **Quick Viva Answer:** It uses a thread-safe connection pool in `database/pool.py` that checks out reusable connections within a context manager and checks them back into a queue upon completion.
- **Detailed Defence:** Creating a new TCP connection on every web interaction adds 150ms of overhead. `database/pool.py` maintains a `queue.LifoQueue` of pre-warmed psycopg connections. Code accesses it using `with get_connection() as conn:`, ensuring connections are always returned to the pool even if an unhandled exception occurs.
- **File Reference:** [database/pool.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/database/pool.py)

### Q11: How do you prevent deadlocks when multiple POS checkouts happen simultaneously?
- **Quick Viva Answer:** We sort all cart items alphabetically by `product_id` before acquiring `SELECT ... FOR UPDATE` row locks.
- **Detailed Defence:** Deadlocks occur when Thread 1 locks Product A and waits for B, while Thread 2 locks Product B and waits for A. By sorting all items alphabetically by product ID in [backend/services/pos_ingestion_service.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/backend/services/pos_ingestion_service.py), all concurrent transactions acquire row locks in the exact same order, which mathematically prevents circular wait conditions.
- **File Reference:** [backend/services/pos_ingestion_service.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/backend/services/pos_ingestion_service.py#L110-L125)

---

## 5. Security & Access Control Questions

### Q12: How are passwords stored and verified?
- **Quick Viva Answer:** Passwords are never stored in plaintext. They are hashed using PBKDF2-HMAC-SHA256 with 100,000 rounds and a 16-byte random salt, verified using constant-time comparison.
- **Detailed Defence:** Located in `backend/security/auth_service.py`. Hashing follows `hashlib.pbkdf2_hmac("sha256", password, salt, 100_000)`. Verification uses `hmac.compare_digest` to prevent side-channel timing attacks.
- **File Reference:** [backend/security/auth_service.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/backend/security/auth_service.py#L29-L55)

### Q13: Are your permissions enforced only in the frontend UI?
- **Quick Viva Answer:** No. Permissions are enforced directly on backend service methods using the `@require_permission` decorator in `backend/security/rbac.py`.
- **Detailed Defence:** UI button hiding is merely cosmetic. Sensitive operations like `create_backup()`, `approve_invoice()`, and `ingest_csv()` are wrapped with `@require_permission`. If a user with role `READONLY` attempts to invoke an administrative action, the backend raises `PermissionDeniedError`.
- **File Reference:** [backend/security/rbac.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/backend/security/rbac.py#L80-L105)
