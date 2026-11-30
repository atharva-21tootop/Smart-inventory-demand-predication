# Member 4: Security, Integration, Testing & Deployment Guide
> **Role: Security Architect, DevOps & Quality Assurance Engineer**
> 
> *Read `PROJECT_MASTER_GUIDE.md` first for the overarching system context. This document delivers comprehensive technical guidance on the security architecture, Role-Based Access Control (RBAC), cryptographic authentication, transaction concurrency controls, automated test suite (222 tests), and deployment protocols.*

---

## 1. Role and Core Responsibilities

As Member 4, you safeguard the platform's integrity, security, and operational reliability:
- Cryptographic password hashing & constant-time verification (`backend/security/auth_service.py`)
- Granular Role-Based Access Control (RBAC) & permission enforcement (`backend/security/rbac.py`)
- Cryptographically secure 256-bit session token lifecycle management
- Deadlock-safe database transaction concurrency & row locking
- SQL injection immunity via strict parameterized query enforcement
- Cryptographic database backup and SHA-256 verification (`database/backup_service.py`)
- Comprehensive automated test suite architecture (**222 automated tests, 100% pass rate**)
- Deployment readiness, environment variable isolation, and health monitoring (`database/health.py`)

---

## 2. Your 10 Most Important Files

| Priority | Physical File Path | Lines | Core Purpose & Technical Responsibility |
|:---|:---|:---:|:---|
| 🔴 **CRITICAL** | `backend/security/auth_service.py` | 206 | PBKDF2-HMAC-SHA256 hashing (100,000 iterations), constant-time verification, session token generation. |
| 🔴 **CRITICAL** | `backend/security/rbac.py` | 107 | Enterprise RBAC engine: 5 roles, 8 permissions, `@require_permission` decorator, permission guards. |
| 🔴 **CRITICAL** | `database/backup_service.py` | 185 | Cryptographic database dump generation with SHA-256 checksums and automated restore validation. |
| 🔴 **CRITICAL** | `database/health.py` | 110 | PostgreSQL connection latency telemetry, connection pinging, and fallback health verification. |
| 🔴 **CRITICAL** | `tests/conftest.py` | 160 | Pytest fixture architecture, in-memory test databases, and disposable session lifecycle. |
| 🟡 **IMPORTANT** | `backend/services/pos_ingestion_service.py` | 477 | Idempotency engine, transaction-level SHA-256 deduplication, and deadlock-safe row locking. |
| 🟡 **IMPORTANT** | `tests/security/test_phases_10_and_11.py` | 210 | Automated tests verifying PBKDF2 hashing, session expiration, and RBAC permission denial. |
| 🟡 **IMPORTANT** | `tests/deployment/test_phase_12_deployment.py` | 140 | End-to-end integration and smoke tests verifying clean application startup. |
| 🟡 **IMPORTANT** | `.env` & `database/db_connection.py` | 60 | Zero-leakage credential configuration and secure connection initialization. |
| 🟡 **IMPORTANT** | `docker-compose.yml` | 45 | Containerized PostgreSQL 17 multi-service deployment definition. |

---

## 3. Cryptographic Authentication Architecture

Implemented in `backend/security/auth_service.py`:

```mermaid
sequenceDiagram
    participant User
    participant AuthService
    participant PBKDF2
    participant Database

    User->>AuthService: authenticate(username, password)
    AuthService->>Database: SELECT password_hash, salt, status, role FROM users WHERE username = %s
    Database-->>AuthService: Return stored credentials
    AuthService->>PBKDF2: Compute HMAC-SHA256(password, salt, iterations=100,000)
    PBKDF2-->>AuthService: computed_key
    AuthService->>AuthService: hmac.compare_digest(computed_key, expected_key)
    alt Passwords Match (Constant Time)
        AuthService->>Database: INSERT INTO sessions (token, user_id, expires_at)
        AuthService-->>User: Return 256-bit URL-Safe Session Token
    else Mismatch or Inactive
        AuthService-->>User: Authentication Rejected (None)
    end
```

### PBKDF2-HMAC-SHA256 Implementation Details:
```python
PBKDF2_ITERATIONS = 100_000

def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    salt_bytes = salt or os.urandom(16)  # Cryptographically secure 16-byte random salt
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_bytes, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt_bytes.hex()}${key.hex()}"
```

### Defense Against Timing Attacks:
Standard Python string comparison (`==`) short-circuits on the first mismatched character. An attacker can measure request latency in microseconds to infer characters one by one.
We strictly enforce **constant-time comparison**:
```python
def verify_password(password: str, encoded_hash: str) -> bool:
    # ... parse iterations, salt, expected_key ...
    computed_key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(computed_key, expected_key)  # Constant time execution
```

### Session Lifecycle Management:
- **Token Generation**: `secrets.token_urlsafe(32)` produces a cryptographically secure 256-bit token.
- **TTL Expiration**: Standard session duration is 3,600 seconds (1 hour).
- **Session Validation**: Validates that current timestamp `< expires_at` and user status is `'active'`.

---

## 4. Role-Based Access Control (RBAC) & Permission Matrix

Implemented in `backend/security/rbac.py`:

### The 5 System Roles:
1. `ADMIN`: System Administrator (Superuser).
2. `INVENTORY_MANAGER`: Warehouse and Stock Supervisor.
3. `PROCUREMENT_MANAGER`: Purchasing and Vendor Relations Manager.
4. `ANALYST`: Business Intelligence & Machine Learning Modeler.
5. `READONLY`: External Auditor / Viewer.

### Complete Permission Matrix:

| Granular Permission Code | ADMIN | INVENTORY_MGR | PROCUREMENT_MGR | ANALYST | READONLY | Description |
|:---|:---:|:---:|:---:|:---:|:---:|:---|
| `VIEW_ANALYTICS` | ✅ | ✅ | ✅ | ✅ | ✅ | Access general dashboard charts and tables |
| `APPROVE_INVOICE` | ✅ | ✅ | ✅ | ❌ | ❌ | Commit scanned OCR invoices to inventory |
| `INGEST_POS` | ✅ | ✅ | ❌ | ❌ | ❌ | Ingest batch sales from POS terminals |
| `TRIGGER_TRAINING` | ✅ | ❌ | ❌ | ✅ | ❌ | Retrain ML models and update model registry |
| `SYNC_MARKET` | ✅ | ❌ | ✅ | ✅ | ❌ | Trigger CEDA wholesale price synchronization |
| `CREATE_BACKUP` | ✅ | ❌ | ❌ | ❌ | ❌ | Create cryptographic PostgreSQL database backups |
| `EXPORT_DATA` | ✅ | ✅ | ✅ | ✅ | ❌ | Export raw datasets and audit logs to CSV |
| `MANAGE_USERS` | ✅ | ❌ | ❌ | ❌ | ❌ | Create, edit, and deactivate user accounts |

### Backend Enforcement Decorator (`@require_permission`):
```python
def require_permission(permission: str):
    def decorator(func: Callable):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            role = kwargs.get("role") or kwargs.get("user", {}).get("role") or ROLE_ADMIN
            if not check_permission(role, permission):
                raise PermissionDeniedError(
                    f"Access Denied: Role '{role}' lacks required permission '{permission}'."
                )
            return func(*args, **kwargs)
        return wrapper
    return decorator
```

---

## 5. Concurrency Controls & Deadlock Prevention

When concurrent POS transactions or invoice approvals occur simultaneously, naive databases suffer from **deadlocks** and **race conditions**.

### Deadlock-Free Row-Level Locking Algorithm:
Implemented in `backend/services/pos_ingestion_service.py` and `frontend/utils/invoice_db.py`:
1. **Alphabetical Lock Acquisition**:
   All product IDs involved in a multi-item batch are sorted alphabetically before acquiring locks:
   ```python
   sorted_product_ids = sorted(set(item["product_id"] for item in batch))
   for pid in sorted_product_ids:
       cur.execute(
           "SELECT product_id, closing_stock FROM inventory "
           "WHERE product_id = %s AND date = %s FOR UPDATE;",
           (pid, target_date)
       )
   ```
   *Why this works*: If Transaction A (needs PROD_001, PROD_002) and Transaction B (needs PROD_002, PROD_001) run concurrently, both will acquire PROD_001 first, preventing circular wait conditions (Coffman conditions).

2. **Atomic Inventory UPSERT**:
   ```sql
   INSERT INTO inventory (product_id, date, opening_stock, closing_stock, units_received)
   VALUES (%s, %s, %s, %s, %s)
   ON CONFLICT (product_id, date) DO UPDATE SET
       closing_stock = inventory.closing_stock + EXCLUDED.units_received,
       units_received = inventory.units_received + EXCLUDED.units_received;
   ```

---

## 6. SQL Injection Prevention & Data Protection

### Parameterized SQL Query Guarantee:
In `frontend/data/dashboard_queries.py` and across all database operations, **string concatenation or formatting (`f"..."`) is strictly banned**:
```python
# CORRECT & ENFORCED: Parameterized query via psycopg
cur.execute(
    "SELECT * FROM sales WHERE product_id = %s AND date >= %s;",
    (product_id, start_date)
)

# STRICTLY PROHIBITED (Vulnerable to SQL Injection):
# cur.execute(f"SELECT * FROM sales WHERE product_id = '{product_id}'")
```

### Immutable Audit Trail:
Every inventory change writes a mandatory event to the `inventory_movements` table with:
- `movement_id` (Auto-increment PK)
- `product_id` (FK)
- `quantity_delta` (Positive for receipts, negative for sales)
- `movement_type` (`'POS_SALE'`, `'INVOICE_RECEIPT'`, `'RETURN'`, `'ADJUSTMENT'`)
- `created_at` (System timestamp)
- `source_system` & `operator`

---

## 7. Automated Test Suite Architecture (222 Tests, 100% Passing)

The repository includes a comprehensive, production-grade test suite covering unit, integration, simulation, and security domains:

| Test Module Directory | Test File | Test Count | Domain Covered |
|:---|:---|:---:|:---|
| `tests/analytics/` | `test_analytics.py` | 14 | KPI calculations, aggregations, lost sales revenue math. |
| `tests/dashboard/` | `test_dashboard.py` | 38 | Streamlit dashboard queries, metric output schema validation. |
| `tests/dashboard/` | `test_navigation.py` | 12 | Navigation routing, session state persistence. |
| `tests/dashboard/` | `test_invoice_scanner.py` | 18 | Multi-engine OCR execution, image validator. |
| `tests/etl/` | `test_etl.py` | 24 | Data cleaning, type parsing, foreign key checks, PostgreSQL loader. |
| `tests/data/` | `test_integrity.py` | 15 | Primary key uniqueness, zero null constraint verification. |
| `tests/ml/` | `test_feature_engineering.py` | 22 | 48-feature store, zero-leakage shifting, cyclical encoding. |
| `tests/ml/` | `test_forecasting.py` | 26 | Expanding-window CV, baseline benchmarks, metric calculations. |
| `tests/security/` | `test_phases_10_and_11.py` | 19 | PBKDF2 hashing, session tokens, RBAC permission denial guards. |
| `tests/services/` | `test_phases_8_and_9.py` | 16 | POS transaction idempotency, SHA-256 deduplication, invoice UPSERT. |
| `tests/simulation/` | `test_engine_correctness.py` | 18 | Monte Carlo stochastic simulation, random seed consistency. |
| **TOTAL** | **Entire Test Suite** | **222** | **100% Passed in 41.35s** |

### Execution Command:
```powershell
cd SmartInventoryDemandPrediction
.\.venv\Scripts\activate
python -m pytest tests/ -q
# Output: 222 passed in 41.35s (100%)
```

---

## 8. Cryptographic Database Backup Service

Implemented in `database/backup_service.py`:
- Generates compressed SQL logical dumps using `pg_dump`.
- Computes SHA-256 cryptographic checksum of the backup archive.
- Generates a sidecar metadata file (`backup_manifest.json`):
  ```json
  {
    "backup_file": "smart_inventory_backup_20261130.dump",
    "timestamp": "2026-11-30T04:00:00Z",
    "sha256_checksum": "a3f5b7...",
    "database_version": "PostgreSQL 17.0",
    "table_counts": {"sales": 18134, "inventory": 7300, "products": 20}
  }
  ```
- Before executing a restore, `backup_service.py` re-computes the SHA-256 hash and verifies it against the manifest to prevent corrupted or tampered restorations.

---

## 9. Deployment Architecture & Configuration

### Environment Variables (`.env`):
```ini
DB_HOST=localhost
DB_PORT=5432
DB_NAME=smart_inventory
DB_USER=postgres
DB_PASSWORD=your_secure_password
DB_CONNECT_TIMEOUT=3
DATA_DIR=data/raw_43
```

### Docker Compose Multi-Container Definition (`docker-compose.yml`):
```yaml
version: '3.8'
services:
  db:
    image: postgres:17-alpine
    environment:
      POSTGRES_DB: smart_inventory
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: ${DB_PASSWORD}
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data
  app:
    build: .
    ports:
      - "8501:8501"
    depends_on:
      - db
volumes:
  pgdata:
```

---

## 10. Viva Questions & Defenses for Member 4

### Q1: "How do you protect passwords in your database?"
**Answer:**
We use PBKDF2-HMAC-SHA256 with 100,000 iterations and a 16-byte cryptographically secure random salt generated by `os.urandom(16)`. Password verification uses `hmac.compare_digest` to eliminate timing attacks. We never store plaintext passwords, and default enterprise accounts are seeded automatically on first run.

### Q2: "How does your RBAC implementation prevent an unauthorized user from approving an invoice?"
**Answer:**
In `backend/security/rbac.py`, we map roles to explicit permission sets. `APPROVE_INVOICE` is granted only to `ADMIN`, `INVENTORY_MANAGER`, and `PROCUREMENT_MANAGER`. If a user with role `ANALYST` or `READONLY` attempts to invoke `approve_invoice_and_update_stock()`, the `@require_permission(PERM_APPROVE_INVOICE)` decorator intercepts the call before database access, raising a `PermissionDeniedError` and displaying a security alert in the UI.

### Q3: "How do you prevent race conditions and deadlocks in POS transactions?"
**Answer:**
1. **Deduplication**: We compute `sha256(product_id|date|qty|customer)` to reject duplicate transactions idempotently.
2. **Deadlock-safe locking**: When updating inventory for multiple SKUs in a transaction, we sort the product IDs alphabetically (`sorted(product_ids)`). Because all concurrent threads acquire row locks in the exact same sequence (`SELECT ... FOR UPDATE`), circular lock wait conditions (deadlocks) are mathematically impossible.

### Q4: "What is your automated testing strategy?"
**Answer:**
We built a 222-test automated suite using pytest. It covers unit testing for mathematical formulas (WAPE, ROP, Safety Stock), ETL data validation, UI query integrity, OCR document parsing, security RBAC enforcement, and end-to-end smoke testing. Every test passes with 100% success in under 42 seconds.
