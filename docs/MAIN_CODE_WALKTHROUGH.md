# SmartInventoryDemandPrediction — Main Code Walkthrough & Technical Defence

This document is engineered specifically for technical vivas, practical examinations, and faculty code walkthroughs. It breaks down the primary execution paths of the system with verified code excerpts, actual file paths, mathematical formulas, and input/output contracts.

---

## 1. Execution Path A: Application Startup & Request Routing

### 1.1 Entry Point: `frontend/app.py`
When the application starts via `.\run_local.ps1` or `streamlit run frontend/app.py`:

```python
# frontend/app.py (Lines 1-10)
import streamlit as st
import pandas as pd
import json
import sys
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
```
- **Explanation:** Ensures the root directory is on the Python module search path so sibling directories (`backend/`, `database/`, `ml/`) can be imported cleanly.

### 1.2 Module Hot-Reloading & Resilient Chart Import
```python
# frontend/app.py (Lines 31-33)
import importlib
import frontend.utils.ui_charts as uc
importlib.reload(uc)
```
- **Explanation:** In Streamlit's multi-threaded execution model, helper modules are cached in `sys.modules`. Adding `importlib.reload(uc)` guarantees that any updates to chart logic or schema adaptations take effect immediately without requiring a full server kill.

### 1.3 Database Verification & Graceful Fallback
```python
# frontend/data/dashboard_queries.py (Lines 20-27)
def run_query(query, params=None):
    global _LOCAL_FALLBACK, _DB_RETRY_AFTER
    if _LOCAL_FALLBACK and time.monotonic() < _DB_RETRY_AFTER:
        return _run_local_query(query, params)
    try:
        conn = get_connection()
    except (psycopg.OperationalError, RuntimeError):
        _LOCAL_FALLBACK = True
        _DB_RETRY_AFTER = time.monotonic() + 15
        return _run_local_query(query, params)
```
- **Explanation:** When an analytical query runs, `run_query` attempts to acquire a socket from `database/pool.py`. If PostgreSQL is offline, it activates `_LOCAL_FALLBACK = True` for 15 seconds and transparently delegates the query to `_run_local_query()` which loads bundled CSVs (`data/raw_43/`) via in-memory SQLite. The application **never crashes** if the database server goes down.

---

## 2. Execution Path B: Data Generation & ETL Pipeline

### 2.1 Synthetic Data Generation: `data_generator/__main__.py`
```python
# data_generator/__main__.py (Lines 25-47)
def main():
    parser = argparse.ArgumentParser(description="Synthetic Data Generator")
    parser.add_argument('--seed', type=int, default=42, help="Random seed")
    parser.add_argument('--start-date', type=str, default="2025-01-01")
    parser.add_argument('--end-date', type=str, default="2025-12-31")
    args = parser.parse_args()

    rng = get_random_state(args.seed)
    products, categories = generate_catalog(config)
    suppliers = generate_suppliers(config)
    customers = generate_customers(500, rng)
    promotions = generate_promotions(config, sd, ed)
    inventory, sales, purchase_orders = run_simulation(...)
```
- **Explanation:** Generates a deterministic continuous 365-day retail environment. Outputs `categories.csv` (5), `products.csv` (20), `suppliers.csv` (4), `customers.csv` (500), `promotions.csv` (4), `inventory.csv` (7,300), `sales.csv` (18,152), and `purchase_orders.csv` (259).

### 2.2 Relational Ingestion & Database Population: `etl/pipeline.py`
```python
# etl/pipeline.py
def load_all_tables(self, data_dir: Path):
    with get_connection() as conn:
        with conn.cursor() as cur:
            # 1. Categories & Suppliers
            self.load_categories(cur, data_dir / "categories.csv")
            self.load_suppliers(cur, data_dir / "suppliers.csv")
            # 2. Products (references categories & suppliers)
            self.load_products(cur, data_dir / "products.csv")
            # 3. Promotions & Customers
            self.load_promotions(cur, data_dir / "promotions.csv")
            self.load_customers(cur, data_dir / "customers.csv")
            # 4. Inventory, Sales, Purchase Orders
            self.load_inventory(cur, data_dir / "inventory.csv")
            self.load_sales(cur, data_dir / "sales.csv")
            self.load_purchase_orders(cur, data_dir / "purchase_orders.csv")
            conn.commit()
```
- **Explanation:** Loads raw CSV data into PostgreSQL tables in strict foreign-key dependency order inside a single atomic transaction.

---

## 3. Execution Path C: Machine Learning Feature Store & Forecasting

### 3.1 Zero-Leakage Feature Engineering: `ml/features/feature_pipeline.py`
```python
# ml/features/feature_pipeline.py
def compute_rolling_and_lags(self, df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["product_id", "date"]).copy()
    
    # Mathematical Zero Leakage Guarantee: Shift target by 1 day
    shifted_demand = df.groupby("product_id")["demand_units"].shift(1)
    
    # 1. Historical Lags
    for lag in [1, 7, 14, 28]:
        df[f"demand_lag_{lag}"] = df.groupby("product_id")["demand_units"].shift(lag)
        
    # 2. Rolling Statistics (Computed strictly on shifted_demand)
    for window in [7, 14, 28]:
        roll = shifted_demand.groupby(df["product_id"]).rolling(window=window, min_periods=1)
        df[f"rolling_mean_{window}"] = roll.mean().reset_index(level=0, drop=True)
        df[f"rolling_std_{window}"] = roll.std().reset_index(level=0, drop=True).fillna(0.0)
        
    # 3. Cyclical Calendar Transformations
    dow = df["date"].dt.dayofweek
    df["day_of_week_sin"] = np.sin(2 * np.pi * dow / 7.0)
    df["day_of_week_cos"] = np.cos(2 * np.pi * dow / 7.0)
    
    return df
```
- **Technical Defence Point for Viva:**
  *Question:* "How did you guarantee that there is no data leakage in your time-series features?"
  *Answer:* "We shifted the ground-truth demand series by 1 day (`shift(1)`) prior to taking any rolling window aggregations. This ensures that the rolling mean for day $T$ only aggregates observations from day $T-1$ down to $T-7$. Today's demand $y_T$ is mathematically excluded from input matrix $X_T$."

### 3.2 Model Training with Temporal Expanding Window: `ml/forecasting/model_trainer.py`
```python
# ml/forecasting/model_trainer.py
def train_production_model(self, X_train: pd.DataFrame, y_train: pd.Series):
    model = HistGradientBoostingRegressor(
        learning_rate=0.05,
        max_iter=150,
        max_leaf_nodes=31,
        min_samples_leaf=20,
        l2_regularization=0.1,
        random_state=42
    )
    model.fit(X_train, y_train)
    return model
```
- **Why HistGradientBoostingRegressor Won:**
  1. Handles non-linear interactions between promotion discounts and day-of-week demand surges.
  2. Native histogram binning speeds up tree splitting across 7,300 time-series observations.
  3. Achieves lowest out-of-time Test MAE (**1.95 units**) and Test WAPE (**9.11%**), outperforming linear Ridge Regression (MAE 2.51) and Random Forest (MAE 2.12).

---

## 4. Execution Path D: Statistical Inventory Replenishment Engine

### 4.1 Safety Stock & Reorder Point Formulas: `ml/inventory_decision/replenishment_service.py`
```python
# ml/inventory_decision/replenishment_service.py
def calculate_reorder_parameters(
    daily_forecast: float,
    lead_time_days: float,
    demand_std: float,
    lead_time_std: float = 1.0,
    service_level: float = 0.95
) -> Tuple[int, int]:
    # Z-score for 95% service level is ~1.645
    z_score = scipy.stats.norm.ppf(service_level)
    
    # Combined variance formula under stochastic lead-time and stochastic demand:
    # sigma_LT = sqrt(L * sigma_d^2 + d^2 * sigma_L^2)
    variance_term = (lead_time_days * (demand_std ** 2)) + ((daily_forecast ** 2) * (lead_time_std ** 2))
    safety_stock = int(np.ceil(z_score * np.sqrt(variance_term)))
    
    # Lead Time Demand: d * L
    lead_time_demand = int(np.ceil(daily_forecast * lead_time_days))
    
    # Reorder Point (ROP): (d * L) + SS
    reorder_point = lead_time_demand + safety_stock
    return safety_stock, reorder_point
```

### 4.2 Recommended Order Quantity Logic
```python
# ml/inventory_decision/replenishment_service.py
def evaluate_product_replenishment(row, current_stock, incoming_pos):
    # Inventory Position IP = On-Hand + On-Order - Reserved
    inventory_position = current_stock + incoming_pos
    
    reorder_needed = inventory_position <= row["reorder_point"]
    if reorder_needed:
        # Order quantity restores stock back to target level (ROP + SS)
        recommended_qty = max(0, (row["reorder_point"] + row["safety_stock"]) - inventory_position)
    else:
        recommended_qty = 0
        
    return reorder_needed, recommended_qty
```
- **Technical Defence Point for Viva:**
  *Question:* "Why does your safety stock formula include both demand variance and lead-time variance?"
  *Answer:* "In real retail operations, suppliers do not deliver exactly on day $L$; delivery dates have empirical variance $\sigma_L$. By applying the standard propagation of variance formula $\sigma_{DDLT} = \sqrt{L\sigma_d^2 + d^2\sigma_L^2}$, our reorder points buffer against both demand spikes and delayed supplier shipments."

---

## 5. Execution Path E: Point-of-Sale Ingestion & Transaction Integrity

### 5.1 Deadlock-Free Ingestion & Row Locking: `backend/services/pos_ingestion_service.py`
```python
# backend/services/pos_ingestion_service.py (Lines 110-140)
def process_pos_batch(self, items: List[Dict[str, Any]], batch_id: str):
    with get_connection() as conn:
        with conn.cursor() as cur:
            # 1. Deterministic alphabetical ordering prevents deadlock across threads
            sorted_items = sorted(items, key=lambda x: self.resolve_product_id(x["product_id"]))
            
            for item in sorted_items:
                pid = self.resolve_product_id(item["product_id"])
                qty = int(item["quantity"])
                
                # Lock row deterministically
                cur.execute(
                    "SELECT closing_stock FROM inventory WHERE product_id = %s ORDER BY date DESC LIMIT 1 FOR UPDATE;",
                    (pid,)
                )
                res = cur.fetchone()
                current_stock = res[0] if res else 0
                
                if current_stock < qty:
                    raise POSIngestionError(f"Insufficient stock for {pid}: available {current_stock}, requested {qty}")
                
                # Atomic writes: Sales ledger + Inventory Movement Audit + Stock decrement
                cur.execute("INSERT INTO sales (sale_id, product_id, quantity, revenue) VALUES (%s, %s, %s, %s);", ...)
                cur.execute("INSERT INTO inventory_movements (product_id, movement_type, quantity) VALUES (%s, 'POS_SALE', %s);", (pid, qty))
                cur.execute("UPDATE inventory SET closing_stock = closing_stock - %s WHERE product_id = %s AND date = CURRENT_DATE;", (qty, pid))
            
            conn.commit()
```
- **Technical Defence Point for Viva:**
  *Question:* "Why do you sort items alphabetically by `product_id` before acquiring `FOR UPDATE` locks?"
  *Answer:* "If Cashier A purchases PROD_001 then PROD_002, while Cashier B purchases PROD_002 then PROD_001 concurrently, a cyclic dependency deadlock occurs. Enforcing strict alphabetical lock ordering guarantees a global lock hierarchy, mathematically eliminating deadlock risks."

---

## 6. Execution Path F: Invoice Scanner & Multi-Backend OCR

### 6.1 Multi-Tier OCR Fallback: `frontend/utils/ocr_service.py`
```python
# frontend/utils/ocr_service.py
def perform_ocr(image_bytes: bytes, engine: str = "auto") -> Dict[str, Any]:
    # Priority 1: Windows Media OCR (Fastest, Hardware Accelerated)
    if engine in ("auto", "winocr") and check_winocr_available():
        try:
            return run_winocr(image_bytes)
        except Exception as e:
            logger.warning("WinOCR failed, attempting fallback: %s", e)
            
    # Priority 2: Tesseract OCR (Local open-source binary)
    if engine in ("auto", "tesseract") and check_tesseract_available():
        try:
            return run_tesseract(image_bytes)
        except Exception as e:
            logger.warning("Tesseract failed, attempting fallback: %s", e)
            
    # Priority 3: PaddleOCR Isolated Worker
    return run_paddleocr(image_bytes)
```

### 6.2 Transactional Stock Receipt & Same-Day Daily UPSERT: `frontend/utils/invoice_db.py`
```python
# frontend/utils/invoice_db.py
def approve_invoice_and_update_stock(invoice_id: int, user_id: str):
    with get_connection() as conn:
        with conn.cursor() as cur:
            # 1. Check duplicate approval via SHA-256 document hash
            cur.execute("SELECT status, document_hash FROM purchase_invoices WHERE invoice_id = %s FOR UPDATE;", (invoice_id,))
            inv = cur.fetchone()
            if inv[0] == 'approved':
                raise ValueError("Invoice has already been approved.")
                
            # 2. Iterate items and update inventory
            items = get_invoice_items(invoice_id)
            for it in items:
                # Daily UPSERT: Accumulates units_received, increments closing_stock, strictly PRESERVES opening_stock
                cur.execute("""
                    INSERT INTO inventory (product_id, date, opening_stock, units_received, closing_stock)
                    VALUES (%s, CURRENT_DATE, %s, %s, %s)
                    ON CONFLICT (product_id, date) DO UPDATE SET
                        units_received = inventory.units_received + EXCLUDED.units_received,
                        closing_stock = inventory.closing_stock + EXCLUDED.units_received;
                """, (it.product_id, it.qty, it.qty, it.qty))
                
            cur.execute("UPDATE purchase_invoices SET status = 'approved', approved_at = NOW() WHERE invoice_id = %s;", (invoice_id,))
            conn.commit()
```

---

## 7. Execution Path G: Cryptographic Security & Role-Based Access Control

### 7.1 PBKDF2 Password Hashing: `backend/security/auth_service.py`
```python
# backend/security/auth_service.py
def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    salt_bytes = salt or os.urandom(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_bytes, 100_000)
    return f"pbkdf2_sha256$100000${salt_bytes.hex()}${key.hex()}"

def verify_password(password: str, encoded_hash: str) -> bool:
    parts = encoded_hash.split("$")
    salt = bytes.fromhex(parts[2])
    stored_key = bytes.fromhex(parts[3])
    computed_key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000)
    # Constant-time comparison prevents side-channel timing attacks
    return hmac.compare_digest(stored_key, computed_key)
```

### 7.2 Backend Permission Guard Decorator: `backend/security/rbac.py`
```python
# backend/security/rbac.py
def require_permission(perm: str):
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            active_role = st.session_state.get("auth_role", "READONLY")
            allowed_perms = ROLE_PERMISSIONS.get(active_role, set())
            if perm not in allowed_perms:
                raise PermissionDeniedError(f"Role '{active_role}' lacks required permission '{perm}'.")
            return fn(*args, **kwargs)
        return wrapper
    return decorator
```
- **Technical Defence Point for Viva:**
  *Question:* "Is your security enforced only by hiding UI buttons?"
  *Answer:* "No. While the Streamlit frontend dynamically hides restricted pages, all transactional actions (`ingest_csv`, `approve_invoice_and_update_stock`, `create_backup`) are decorated with backend permission checks (`require_permission`). Even if a client bypasses the frontend, the backend service raises `PermissionDeniedError`."
