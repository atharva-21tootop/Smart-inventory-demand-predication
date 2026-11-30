# SmartInventoryDemandPrediction — Database and Backend Engineering Guide

## 1. Database Architecture & Persistence Strategy

### 1.1 Dual-Engine Architecture: PostgreSQL + SQLite Fallback
The platform implements a resilient dual-database design:
1. **Primary Production Store: PostgreSQL (17 / 18)**
   - Used for all production operations, ACID transactions, row-level locking (`SELECT ... FOR UPDATE`), and analytical SQL aggregations.
   - Accessed via a custom, thread-safe connection pool ([database/pool.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/database/pool.py)) managing reusable client sockets.
2. **Offline / Standalone Fallback: SQLite (In-Memory) + Bundled CSVs (`data/raw_43/`)**
   - Implemented in [database/local_data.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/database/local_data.py) and [frontend/data/dashboard_queries.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/frontend/data/dashboard_queries.py).
   - If PostgreSQL is down or credentials are unconfigured, analytical queries execute against in-memory SQLite tables populated from validated static CSVs.
   - Enables complete, offline student evaluations and vivas without external database server dependencies.

---

## 2. Complete Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    CATEGORIES ||--o{ PRODUCTS : categorizes
    SUPPLIERS ||--o{ PRODUCTS : supplies
    SUPPLIERS ||--o{ PURCHASE_ORDERS : fulfills
    PRODUCTS ||--o{ PURCHASE_ORDERS : ordered_in
    CUSTOMERS ||--o{ SALES : places
    PRODUCTS ||--o{ SALES : sold_in
    PROMOTIONS ||--o{ SALES : discounts
    PRODUCTS ||--o{ INVENTORY : tracks_daily
    SUPPLIERS ||--o{ PURCHASE_INVOICES : bills
    PURCHASE_INVOICES ||--o{ PURCHASE_INVOICE_ITEMS : contains
    PRODUCTS ||--o{ PURCHASE_INVOICE_ITEMS : itemized_as
    PRODUCTS ||--o{ POS_TRANSACTION_ITEMS : scanned_in
    POS_TRANSACTIONS ||--o{ POS_TRANSACTION_ITEMS : includes
    PRODUCTS ||--o{ INVENTORY_MOVEMENTS : logs_movement

    CATEGORIES {
        int category_id PK
        varchar category_name
    }

    SUPPLIERS {
        varchar supplier_id PK
        varchar supplier_name
        varchar contact_info
        int nominal_lead_time_days
    }

    PRODUCTS {
        varchar product_id PK
        varchar product_name
        int category_id FK
        numeric base_price
        numeric cost_price
        varchar popularity_class
        varchar demand_pattern_class
        varchar supplier_id FK
        varchar stock_unit
    }

    CUSTOMERS {
        varchar customer_id PK
        varchar age_group
        varchar location
        varchar customer_segment
    }

    PROMOTIONS {
        varchar promotion_id PK
        varchar promotion_name
        numeric discount_percentage
        date start_date
        date end_date
    }

    SALES {
        varchar sale_id PK
        date date
        varchar product_id FK
        varchar customer_id FK
        int quantity
        numeric unit_price
        numeric discount_applied
        numeric revenue
        varchar promotion_id FK
    }

    INVENTORY {
        serial inventory_id PK
        varchar product_id FK
        date date
        int opening_stock
        int units_received
        int true_demand
        int observed_units_sold
        int lost_sales_units
        int closing_stock
        boolean stockout_flag
    }

    PURCHASE_ORDERS {
        varchar purchase_order_id PK
        varchar product_id FK
        varchar supplier_id FK
        date order_date
        int quantity_ordered
        date expected_delivery_date
        date actual_delivery_date
    }

    PURCHASE_INVOICES {
        serial invoice_id PK
        varchar supplier_id FK
        date invoice_date
        varchar document_path
        varchar document_hash
        varchar status
        timestamp approved_at
    }

    PURCHASE_INVOICE_ITEMS {
        serial item_id PK
        int invoice_id FK
        varchar product_id FK
        varchar raw_line_text
        numeric canonical_quantity
        numeric conversion_factor
    }

    POS_TRANSACTIONS {
        varchar transaction_id PK
        varchar payload_hash
        timestamp created_at
        varchar status
    }

    POS_TRANSACTION_ITEMS {
        serial item_id PK
        varchar transaction_id FK
        varchar product_id FK
        int quantity
        numeric unit_price
    }

    INVENTORY_MOVEMENTS {
        serial movement_id PK
        varchar product_id FK
        varchar movement_type
        int quantity
        timestamp created_at
    }
```

---

## 3. Table Definitions & Integrity Constraints

### 3.1 Constraints & Data Integrity
1. **Positive Financial Bounds:** All price columns enforce strict positive checks (`base_price > 0`, `cost_price > 0`, `quantity > 0`).
2. **Promotions Integrity:** `discount_percentage` enforces `CHECK (discount_percentage >= 0 AND discount_percentage <= 1)`. `CHECK (end_date >= start_date)`.
3. **Compound Uniqueness:**
   - `inventory`: `UNIQUE (product_id, date)` ensures only one stock ledger row exists per product-day.
   - `purchase_invoices`: Conditional unique index on `document_hash` where `status = 'approved'` prevents duplicate vendor payments.
   - `market_prices`: `UNIQUE (commodity, market, market_date)` ensures idempotent commodity price ingestion.

---

## 4. Concurrency Management & Row Locking

### 4.1 Deadlock Prevention Strategy
When multiple threads (or POS terminals) attempt to purchase multiple products concurrently, naive locking causes deadlocks:
- *Thread 1* locks Product A, requests Product B.
- *Thread 2* locks Product B, requests Product A $\to$ **DEADLOCK**.

**Solution in [backend/services/pos_ingestion_service.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/backend/services/pos_ingestion_service.py):**
```python
# Sort items deterministically by product_id before locking
sorted_items = sorted(items, key=lambda x: self.resolve_product_id(x["product_id"]))

for item in sorted_items:
    cur.execute(
        "SELECT closing_stock FROM inventory WHERE product_id = %s FOR UPDATE;",
        (item["product_id"],)
    )
```
Enforcing a global, alphabetical locking order guarantees that all threads acquire locks in the identical direction, making cyclic lock waits mathematically impossible.

### 4.2 Safe Same-Day Daily UPSERT
When supplier deliveries arrive on a day that already has inventory records, naive inserts fail on unique constraints.
**Solution in [frontend/utils/invoice_db.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/frontend/utils/invoice_db.py):**
```sql
INSERT INTO inventory (product_id, date, opening_stock, units_received, closing_stock)
VALUES (%s, CURRENT_DATE, %s, %s, %s)
ON CONFLICT (product_id, date) DO UPDATE SET
    units_received = inventory.units_received + EXCLUDED.units_received,
    closing_stock = inventory.closing_stock + EXCLUDED.units_received;
```
This safely increments cumulative arrivals and on-hand stock while **strictly preserving the historical `opening_stock`** recorded at 00:00.

---

## 5. Thread-Safe Connection Pooling (`database/pool.py`)

Standard PostgreSQL connections require TCP three-way handshakes, TLS setup, and backend process spawning. Creating a connection on every Streamlit script execution adds 150–300ms overhead.

### 5.1 Architecture of `ConnectionPool`
- **Internal Structure:** Uses a `queue.LifoQueue` to return recently used "warm" connections, reducing server memory footprint.
- **Health Pre-flight:** When checking out a connection via `checkout()`, it verifies `conn.closed == 0`. If broken, it drops the dead connection and instantiates a clean socket.
- **Configurable Limits:**
  - `min_connections = 2` (pre-seeded on startup)
  - `max_connections = 10`
  - `timeout = 5.0s` (raises timeout error rather than hanging indefinitely)

---

## 6. Cryptographic Backup & Recovery (`database/backup_service.py`)

Located in [database/backup_service.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/database/backup_service.py):
1. **On-Demand Snapshot Generation:** Extracts the live database schema and table rows using `pg_dump` or pure Python SQL table dumps.
2. **SHA-256 Checksum Verification:** Every backup file (`database/backups/backup_YYYYMMDD_HHMMSS.dump`) is accompanied by a `.sha256` manifest.
3. **Automated Restoration:** `restore_backup(dump_file)` validates the SHA-256 signature prior to acquiring exclusive table locks and restoring data.
