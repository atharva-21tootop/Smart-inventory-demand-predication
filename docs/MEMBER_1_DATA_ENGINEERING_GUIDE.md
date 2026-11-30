# Member 1: Data Engineering & Database Guide
> **Role: Data Engineer & Database Administrator**
> 
> *Read the PROJECT_MASTER_GUIDE.md first. This document gives you deeper technical depth on your assigned module.*

---

## 1. Your Role and Responsibilities

As Member 1, you own everything related to **how data enters and is stored in the system**:

| Responsibility | Files You Own |
|---------------|--------------|
| Synthetic data generation | `data_generator/__main__.py` and all submodules |
| ETL pipeline | `etl/pipeline.py`, `etl/extract/`, `etl/transform/`, `etl/validate/`, `etl/load/` |
| Database schema and connections | `database/db_connection.py`, `database/pool.py`, `database/health.py` |
| SQLite offline fallback | `database/local_data.py` |
| POS data storage and integrity | `backend/services/pos_ingestion_service.py` (data storage aspect) |
| Cryptographic backup | `database/backup_service.py` |
| Data quality and audit | `artifacts/reports/data_quality_report.json`, ETL quality logs |

---

## 2. Your 7 Most Important Files

| Priority | File | Lines | What You Must Explain |
|----------|------|-------|----------------------|
| 🔴 CRITICAL | `data_generator/__main__.py` | 157 | How synthetic data is generated from seed=42 |
| 🔴 CRITICAL | `etl/pipeline.py` | 189 | Extract → Clean → Validate → Load workflow |
| 🔴 CRITICAL | `database/db_connection.py` | 60 | psycopg connection, .env credentials, context manager |
| 🔴 CRITICAL | `database/pool.py` | 196 | LifoQueue pool, min/max connections, health check |
| 🟡 IMPORTANT | `database/local_data.py` | 83 | CSV fallback, lru_cache, path resolution |
| 🟡 IMPORTANT | `etl/transform/clean_data.py` | — | Data cleaning functions |
| 🟡 IMPORTANT | `backend/services/pos_ingestion_service.py` | 477 | SHA-256 dedup, FOR UPDATE locking |

---

## 3. Dataset Generation — The Core

### Why Synthetic Data?
Faculty will ask: **"Why not use a real dataset?"**

**Answer:** We chose synthetic data because:
1. Full reproducibility — running with `seed=42` always produces identical data
2. Full control over demand patterns (seasonal, promotional, steady-state)
3. We can inject realistic stockouts, promotions, and supplier lead times
4. No privacy or licensing concerns
5. We can verify our ML model against known ground truth

### How the Generator Works

**Entry point:** `data_generator/__main__.py` → `main()`

```python
# Key arguments (lines 25-31):
parser.add_argument('--seed',       default=42)
parser.add_argument('--start-date', default="2025-01-01")
parser.add_argument('--end-date',   default="2025-12-31")
parser.add_argument('--output-dir', default="data/raw")
```

**Generation sequence:**
```python
rng = get_random_state(args.seed)              # numpy RandomState(42)

products, categories = generate_catalog(config)    # 20 products, 4 categories
suppliers = generate_suppliers(config)              # 4 suppliers
customers = generate_customers(500, rng)            # 500 customer profiles
promotions = generate_promotions(config, sd, ed)    # 4 promotions

inventory, sales, purchase_orders = run_simulation(
    config, products, suppliers, promotions, customers, sd, ed, args.seed
)
# This runs a day-by-day simulation:
# - Each day: stochastic demand generated per product
# - Stock updated: opening_stock → sales → closing_stock
# - If closing_stock < 0: stockout detected, cens_tr=1
# - Purchase orders triggered when stock hits reorder threshold
```

### What Each Generator Module Does

| Module | File | Output |
|--------|------|--------|
| `catalog.py` | `data_generator/catalog.py` | 20 products with pricing, category, popularity_class, demand_pattern_class |
| `suppliers.py` | `data_generator/suppliers.py` | 4 suppliers with nominal_lead_time_days (3–14 days) |
| `customers.py` | `data_generator/customers.py` | 500 customers with region, segment (B2B/B2C/Enterprise) |
| `promotions.py` | `data_generator/promotions.py` | 4 promotions with discount_pct, date ranges |
| `simulation.py` | `data_generator/simulation.py` | Daily demand, inventory, sales transactions, purchase orders |
| `validation.py` | `data_generator/validation.py` | Integrity checks: stock non-negative, PK uniqueness, FK references |

### Output Files (What Gets Created)

```
data/raw/
├── categories.csv      4 rows      (Electronics subcategories)
├── suppliers.csv       4 rows      (Supplier master)
├── products.csv        20 rows     (Product catalog)
├── customers.csv       500 rows    (Customer profiles)
├── promotions.csv      4 rows      (Promotions)
├── sales.csv           18,134 rows (Transactions)
├── inventory.csv       7,300 rows  (Daily stock snapshot: 20 products × 365 days)
└── purchase_orders.csv 259 rows    (Supplier orders)
```

**Key `inventory.csv` columns explained:**

| Column | Meaning |
|--------|---------|
| `opening_stock` | Stock at the start of the day |
| `closing_stock` | Stock at the end of the day (after sales and receipts) |
| `units_received` | Units received from supplier that day |
| `units_sold` | Actual units sold (may be less than demand due to stockout) |
| `true_demand` | Actual demand including lost sales (`units_sold + lost_sales_units`) |
| `cens_tr` | 1 = this day was a stockout (censored demand) |
| `lost_sales_units` | Demand that could not be fulfilled due to no stock |

---

## 4. ETL Pipeline — Moving Data to PostgreSQL

### ETL Architecture

```
data/raw/*.csv
      ↓ csv_extractor.py        (Extract + SHA-256 file hash)
      ↓ clean_data.py           (Remove nulls, strip whitespace, fix types)
      ↓ standardize_dates()     (Convert to YYYY-MM-DD)
      ↓ schema_validation.py    (Check required columns, data types)
      ↓ business_rules.py       (Inventory non-negative, FK references exist)
      ↓ postgres_loader.py      (Batch INSERT with ON CONFLICT SKIP)
      ↓ PostgreSQL smart_inventory database
```

### ETL Entry Point: `etl/pipeline.py`

**Key function: `process_file()`** (lines 24–80)

```python
def process_file(filepath, table_name, pk, date_cols, num_cols, not_nulls, config, run_id):
    # 1. EXTRACT
    data, file_hash = extract_file(filepath)   # reads CSV, computes SHA-256

    # 2. TRANSFORM
    data = clean_dataframe(data)               # strip whitespace, fill NaN
    data = standardize_dates(data, date_cols)  # normalize date strings

    # 3. SCHEMA MAPPING (table-specific column renames)
    if table_name == 'products':
        # Maps: 'category' → category_id (via FK lookup)
        # Maps: 'id' → 'product_id', 'name' → 'product_name'
        ...

    # 4. VALIDATE
    errors = validate_schema(data, columns, num_cols, not_nulls)
    errors += check_duplicates(data, pk)
    if table_name == 'inventory':
        errors += validate_inventory_rules(data)  # closing_stock >= 0

    # 5. LOAD (or save to rejected/)
    if errors:
        save_csv(rejected_path, data)
        return stats_dict_with_errors
    else:
        return load_table(data, table_name, pk)   # INSERT to PostgreSQL
```

### ETL Sub-modules

**`etl/extract/csv_extractor.py`** — `extract_file(filepath)`:
```python
def extract_file(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
    file_hash = hashlib.sha256(content.encode()).hexdigest()
    data = list(csv.DictReader(io.StringIO(content)))
    return data, file_hash
```

**`etl/transform/clean_data.py`** — `clean_dataframe(data)`:
- Strips leading/trailing whitespace from all string values
- Removes rows where primary key is null
- Converts numeric strings to float/int

**`etl/validate/schema_validation.py`** — `validate_schema()`:
- Checks required columns exist
- Validates numeric columns parse without error
- Checks not-null constraints
- `check_duplicates()`: flags duplicate primary keys

**`etl/validate/business_rules.py`** — `validate_inventory_rules()`:
- `closing_stock >= 0` rule
- `units_sold <= opening_stock + units_received` rule

**`etl/load/postgres_loader.py`** — `load_table()`:
```python
# Uses ON CONFLICT DO NOTHING to skip existing records
INSERT INTO {table_name} ({columns}) VALUES %s
ON CONFLICT ({pk}) DO NOTHING
```

### ETL Output (What's Logged)

Each ETL run creates a JSON quality report in `logs/`:
```json
{
  "run_id": "ETL_20261130_030456",
  "table_results": {
    "sales": {
      "extracted": 18134,
      "processed": 18134,
      "validated": 18134,
      "rejected": 0,
      "inserted": 18134,
      "skipped": 0,
      "errors": []
    }
  }
}
```

---

## 5. Database Connection Architecture

### `database/db_connection.py` — Two Access Patterns

**Pattern 1: Direct Connection (simple scripts)**
```python
conn = get_connection(dbname=None, use_pool=False)
# Returns psycopg.connect() with 3-second timeout
# Credentials from .env:
#   DB_HOST=localhost, DB_PORT=5432, DB_NAME=smart_inventory
#   DB_USER=postgres, DB_PASSWORD=<secret>
```

**Pattern 2: Pooled Connection (Streamlit dashboard)**
```python
with get_connection_context(use_pool=True) as conn:
    with conn.cursor() as cur:
        cur.execute("SELECT ...")
        rows = cur.fetchall()
# Connection automatically returned to pool after `with` block
```

### `database/pool.py` — ConnectionPool Class

**Why a custom pool?** psycopg3 doesn't include a built-in connection pool in all configurations. This zero-dependency pool uses Python's standard `queue.LifoQueue`.

**Key design decisions:**
- **LifoQueue (Last-In-First-Out):** Most recently used connections stay warm and are reused first → better performance than FIFO
- **min_connections=2:** Pre-seeded at startup to avoid first-request latency
- **max_connections=10:** Prevents PostgreSQL overload (PostgreSQL default max=100)
- **Health check on every checkout:** `SELECT 1` ping replaces dead connections

```python
def get_connection(self) -> psycopg.Connection:
    while time.time() - start_time < self.timeout:  # 5-second timeout
        try:
            conn, checked_in_time = self._pool.get_nowait()  # get from LIFO queue
            # Replace if idle too long (> 300s) or connection is dead
            if (time.time() - checked_in_time > self.max_idle_seconds) \
               or not self._is_connection_healthy(conn):
                conn.close()
                conn = self._create_new_connection()
            return conn
        except queue.Empty:
            if self._allocated_count < self.max_connections:
                # Create new connection if under limit
                conn = self._create_new_connection()
                self._allocated_count += 1
                return conn
        time.sleep(0.05)
    raise TimeoutError("Pool exhausted")
```

### `database/local_data.py` — SQLite Fallback

When PostgreSQL is unavailable (network down, service stopped), the application loads from CSV:

```python
@lru_cache(maxsize=1)   # cached per process — only reads CSV once
def load_local_tables() -> Dict[str, pd.DataFrame]:
    source = _dataset_dir()   # finds first valid CSV directory
    tables = {name: pd.read_csv(source / f"{name}.csv")
              for name in ("categories", "suppliers", "products", "customers",
                           "promotions", "purchase_orders", "inventory", "sales")}
    # Normalizes column names to match PostgreSQL schema
    return tables
```

**Directory search order:**
1. `data/raw/` (primary)
2. `data/raw_43/` (43-day extension dataset)
3. `data/demo_generated/`
4. `data/raw_42/`

---

## 6. POS Data Storage & Transaction Integrity

**File:** `backend/services/pos_ingestion_service.py`

### SHA-256 Deduplication
```python
def _compute_tx_hash(self, row: Dict[str, Any]) -> str:
    key_parts = [
        str(row.get("product_id", "")),
        str(row.get("date", "")),
        str(row.get("quantity", "")),
        str(row.get("customer_id", "UNKNOWN"))
    ]
    return hashlib.sha256("|".join(key_parts).encode("utf-8")).hexdigest()

# Before insert:
cur.execute("SELECT 1 FROM sales WHERE tx_hash = %s", (tx_hash,))
if cur.fetchone():
    result["skipped"] += 1
    continue   # DUPLICATE — skip this row
```

### Deadlock-Safe Row Locking
```python
# Lock products in SORTED alphabetical order — prevents deadlock
sorted_product_ids = sorted(set(row["product_id"] for row in batch))
for pid in sorted_product_ids:
    cur.execute(
        "SELECT product_id, closing_stock FROM inventory "
        "WHERE product_id = %s AND date = %s FOR UPDATE",
        (pid, today)
    )
# All locks acquired in same alphabetical order → deadlock impossible
```

### Dual Audit Entry
Every POS transaction creates TWO records:
1. `sales` table — the transaction record (what was sold)
2. `inventory_movements` table — the stock movement audit (immutable log)

---

## 7. Database Schema ER Diagram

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
        float on_time_delivery_rate
    }
    products {
        string product_id PK
        string product_name
        int category_id FK
        int supplier_id FK
        float base_price
        float cost_price
        string stock_unit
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
        float unit_price
        float revenue
        string tx_hash
        string source_system
    }
    inventory {
        string product_id FK
        date date
        int opening_stock
        int closing_stock
        int units_received
        int units_sold
        int true_demand
        int cens_tr
        int lost_sales_units
    }
    purchase_orders {
        string order_id PK
        string product_id FK
        int supplier_id FK
        int quantity_ordered
        date order_date
        date expected_delivery
        string status
    }
    promotions {
        string promotion_id PK
        string promotion_name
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
    invoices {
        string invoice_id PK
        string file_hash
        string status
        int supplier_id FK
        datetime created_at
    }
    inventory_movements {
        int movement_id PK
        string product_id FK
        int quantity_delta
        string movement_type
        datetime created_at
        string source_system
    }

    categories ||--o{ products : "contains"
    suppliers   ||--o{ products : "supplies"
    products    ||--o{ sales : "sold in"
    customers   ||--o{ sales : "made"
    products    ||--o{ inventory : "tracked in"
    products    ||--o{ purchase_orders : "ordered via"
    suppliers   ||--o{ purchase_orders : "fulfilled by"
    users       ||--o{ sessions : "has"
    products    ||--o{ inventory_movements : "has"
```

---

## 8. Data Quality Validation

### ETL Validation Rules

| Check | File | Rule |
|-------|------|------|
| Schema validation | `etl/validate/schema_validation.py` | Required columns present, numeric columns parseable |
| Duplicate check | `etl/validate/schema_validation.py` | No duplicate primary keys |
| Null constraint | `etl/validate/schema_validation.py` | Not-null columns have no missing values |
| Inventory rules | `etl/validate/business_rules.py` | closing_stock ≥ 0, units_sold ≤ stock_available |

### Data Quality Report
**File:** `artifacts/reports/data_quality_report.json`

Verified metrics:
```json
{
  "total_source_sales_rows": 18134,
  "valid_sales_rows": 18134,
  "invalid_sales_rows": 0,
  "zero_demand_days_count": 35,
  "zero_target_leakage_verified": true,
  "safety_violations": []
}
```

---

## 9. Tests You Must Understand

| Test File | What It Tests | Key Assertions |
|-----------|--------------|----------------|
| `tests/etl/test_etl.py` | ETL pipeline correctness | All 8 tables load; no validation errors |
| `tests/data/test_integrity.py` | FK and PK integrity | No orphaned records; all FKs valid |
| `tests/simulation/test_demand_hash.py` | Generator reproducibility | seed=42 always produces same records |
| `tests/services/test_phases_8_and_9.py` | POS ingestion + invoice | SHA-256 dedup works; stock updated correctly |
| `tests/conftest.py` | Shared fixtures | Test DB setup, teardown, CSV data loading |

**How to run your tests:**
```powershell
cd SmartInventoryDemandPrediction
.\.venv\Scripts\activate
python -m pytest tests/etl/ tests/data/ tests/simulation/ -v
```

---

## 10. Faculty Questions and Detailed Answers

### Q: "What is in your dataset? Where does it come from?"
**Answer:** Our dataset is 100% synthetic. It is generated by `data_generator/__main__.py` using NumPy random seed 42. The generator simulates 20 electronics products (Smartwatches, Cameras, Headphones, Gaming Mice, etc.), 4 suppliers, 500 customers, and 365 days of daily demand including stockouts and promotions. There is no external dataset URL.

### Q: "How does data enter the PostgreSQL database?"
**Answer:** Through our ETL pipeline (`etl/pipeline.py`). The process is: Extract CSV → Clean (strip whitespace, fix types) → Validate (schema + business rules) → Load to PostgreSQL using psycopg batch INSERT with ON CONFLICT DO NOTHING. The entire process is logged to `logs/etl_quality_report_*.json`.

### Q: "Why do you have both PostgreSQL and SQLite?"
**Answer:** PostgreSQL is the primary database for production use — it provides ACID transactions, row-level locking, and concurrent multi-user access. SQLite (via `database/local_data.py`) is a fallback for when PostgreSQL is unavailable. The fallback reads CSVs from `data/raw_43/` into an in-memory pandas DataFrame structure. The dashboard automatically detects which is available and uses the appropriate source.

### Q: "What is your connection pool? Why is it needed?"
**Answer:** `database/pool.py` implements a custom `ConnectionPool` using Python's `queue.LifoQueue`. Creating a PostgreSQL connection takes ~50ms due to TCP handshake and authentication. If Streamlit re-renders a page (which happens on every user interaction), and each render creates a new connection, we'd exhaust PostgreSQL's connection limit and add 50ms latency to every render. The pool maintains 2 pre-seeded connections and allows up to 10 simultaneous connections, with 5-second checkout timeout.

### Q: "How do you prevent duplicate POS transactions?"
**Answer:** `backend/services/pos_ingestion_service.py` computes a SHA-256 hash of each transaction's key fields (`product_id|date|quantity|customer_id`). Before inserting, it queries `SELECT 1 FROM sales WHERE tx_hash = %s`. If the hash exists, the transaction is skipped. This ensures exact duplicate transactions (e.g., from network retries or double-scanning) are safely rejected.

### Q: "What is 'true_demand' vs 'units_sold'?"
**Answer:** `units_sold` is what was actually recorded in the sales table — but during a stockout, sales are zero even though customers wanted to buy. `true_demand` is the real demand including lost sales: `true_demand = units_sold + lost_sales_units`. Our ML model is trained to predict `true_demand` (from the `inventory.true_demand` column), not `units_sold`, to avoid learning that "no stock = no demand."

---

## 11. Practical Demonstration Sequence

When faculty ask you to demonstrate your work:

1. **Show the data generator:**
   ```powershell
   python -m data_generator --seed 42 --output-dir data/raw --start-date 2025-01-01 --end-date 2025-12-31
   ```
   Show the 8 CSV files created in `data/raw/`

2. **Show the ETL:**
   ```powershell
   python -m etl.pipeline
   ```
   Show the quality report JSON in `logs/`

3. **Show PostgreSQL tables:**
   ```powershell
   # In psql:
   \dt
   SELECT COUNT(*) FROM sales;      -- 18,134
   SELECT COUNT(*) FROM inventory;  -- 7,300
   ```

4. **Show the connection pool:**
   Open `database/pool.py` → explain `LifoQueue`, `get_connection()`, health check

5. **Show data quality:**
   Open `artifacts/reports/data_quality_report.json` — point to `zero_target_leakage_verified: true`

6. **Run your tests:**
   ```powershell
   python -m pytest tests/etl/ tests/data/ -v
   ```

---

## 12. Connections with Other Members

| You Provide | To Member | Purpose |
|-------------|-----------|---------|
| PostgreSQL tables (products, sales, inventory) | Member 2 (ML) | Feature engineering input |
| CSV files in data/raw/ | Member 2 (ML) | Offline fallback for feature extraction |
| Database connection pool | Member 3 (Frontend) | All dashboard SQL queries |
| POS ingestion service | Member 3 (Frontend) | Stock deduction after POS sale |
| `users` and `sessions` tables | Member 4 (Security) | Authentication storage |
| ETL quality logs | Member 4 (Testing) | Test assertions about data integrity |
