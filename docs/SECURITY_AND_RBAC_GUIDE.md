# SmartInventoryDemandPrediction — Security and RBAC Architecture Guide

## 1. Security Architecture Overview

The system implements defense-in-depth across the data, backend service, session, and presentation layers:

```
[Client / Browser Layer]
         |
         v
[Presentation Security (frontend/app.py)]
  - Session verification
  - Dynamic page gating by role
  - Safe sanitization of user inputs
         |
         v
[Backend Security Layer (backend/security/)]
  - PBKDF2-HMAC-SHA256 Password Hashing (100,000 iterations + 16-byte salt)
  - Constant-time verification (hmac.compare_digest)
  - Programmatic permission enforcement (@require_permission)
  - Input validator (positive bounds, path traversal protection)
         |
         v
[Persistence Security (database/)]
  - Parameterized SQL execution (zero string interpolation / SQL injection immune)
  - Deterministic row-level locking (SELECT ... FOR UPDATE)
  - Cryptographic backup manifests (SHA-256)
```

---

## 2. Authentication & Session Management

Located in [backend/security/auth_service.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/backend/security/auth_service.py):

### 2.1 Password Hashing Specification
Plaintext passwords are never stored in memory or database records.
- **Algorithm:** PBKDF2 (Password-Based Key Derivation Function 2) using `HMAC-SHA256`.
- **Rounds / Iterations:** `100,000` iterations (exceeds OWASP minimum recommendations).
- **Salt:** 16 bytes of cryptographically secure random bytes generated via `os.urandom(16)`.
- **Encoded Hash Structure:**
  ```text
  pbkdf2_sha256$100000$<salt_hex>$<derived_key_hex>
  ```

### 2.2 Constant-Time Password Verification
To prevent side-channel timing attacks (where attackers measure tiny microsecond differences in string comparison to guess characters), verification uses `hmac.compare_digest`:
```python
def verify_password(password: str, encoded_hash: str) -> bool:
    parts = encoded_hash.split("$")
    salt = bytes.fromhex(parts[2])
    stored_key = bytes.fromhex(parts[3])
    computed_key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000)
    return hmac.compare_digest(stored_key, computed_key)
```

### 2.3 Cryptographic Session Tokens
- When a user logs in, the system generates a 256-bit URL-safe token via `secrets.token_urlsafe(32)`.
- **TTL (Time to Live):** 3,600 seconds (1 hour).
- **Session Invalidation:** Explicit logout or expired timestamps automatically invalidate the token.

---

## 3. Role-Based Access Control (RBAC) & Permission Matrix

Located in [backend/security/rbac.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/backend/security/rbac.py):

### 3.1 Implemented Application Roles
1. **`ADMIN` (System Administrator):** Complete, unrestricted control over database, backups, users, ML training, and operational workflows.
2. **`INVENTORY_MANAGER` (Warehouse & Stock Lead):** Manages stock reconciliation, approves vendor invoices, monitors reorder points, and reviews replenishment recommendations. Cannot alter user accounts or create backups.
3. **`PROCUREMENT_MANAGER` (Supplier Lead):** Evaluates supplier OTIF, approves purchase orders, tracks lead times, and reviews wholesale market intelligence.
4. **`ANALYST` (Data Scientist / Business Analyst):** Read-only access to sales, customer, promotion, and ML pipeline analytics. Cannot approve invoices, adjust stock, or execute POS transactions.
5. **`READONLY` (Store Cashier / Auditor):** Point-of-sale checkout operations and basic catalog lookup. Restricted from accessing executive reports or ML configurations.

### 3.2 Granular Permission Matrix

| System Permission | `ADMIN` | `INVENTORY_MANAGER` | `PROCUREMENT_MANAGER` | `ANALYST` | `READONLY` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `VIEW_ANALYTICS` | Yes | Yes | Yes | Yes | Yes |
| `APPROVE_INVOICE`| Yes | Yes | Yes | No | No |
| `INGEST_POS` | Yes | Yes | No | No | Yes |
| `TRIGGER_TRAINING`| Yes | No | No | No | No |
| `SYNC_MARKET` | Yes | No | Yes | No | No |
| `CREATE_BACKUP` | Yes | No | No | No | No |
| `EXPORT_DATA` | Yes | Yes | Yes | Yes | No |
| `MANAGE_USERS` | Yes | No | No | No | No |

---

## 4. Backend Authorization Enforcement

A critical security flaw in basic web dashboards is relying solely on hiding frontend UI buttons. If an attacker submits a raw HTTP or Python payload to the service, hidden UI buttons offer zero protection.

Our architecture enforces permissions directly at the **service method boundary** using the `@require_permission` decorator:

```python
# backend/security/rbac.py (Lines 80-100)
def require_permission(perm: str):
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            active_role = st.session_state.get("auth_role", "READONLY")
            allowed = ROLE_PERMISSIONS.get(active_role, set())
            if perm not in allowed:
                raise PermissionDeniedError(
                    f"Access Denied: Role '{active_role}' lacks required permission '{perm}'."
                )
            return fn(*args, **kwargs)
        return wrapper
    return decorator
```

### Applied Examples:
- `BackupService.create_backup()` is protected with `@require_permission("CREATE_BACKUP")`.
- `InvoiceService.approve_invoice()` is protected with `@require_permission("APPROVE_INVOICE")`.
- `POSIngestionService.ingest_csv()` is protected with `@require_permission("INGEST_POS")`.

---

## 5. SQL Injection & Parameter Tampering Prevention

1. **Strict Parameterized Queries:** Every database interaction in `dashboard_queries.py`, `invoice_db.py`, and `pos_ingestion_service.py` uses `%s` parameter placeholders passed as a separate tuple to psycopg.
   ```python
   # SAFE: Parameterized
   cur.execute("SELECT * FROM inventory WHERE product_id = %s AND date >= %s;", (pid, start_date))
   
   # FORBIDDEN: Raw String Formatting (Zero occurrences in codebase)
   # cur.execute(f"SELECT * FROM inventory WHERE product_id = '{pid}'")
   ```
2. **Numeric Validation & Bounds Checking:** Handled by [backend/security/input_validator.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/backend/security/input_validator.py) before values reach SQL layers:
   - Quantities must be positive integers (`qty > 0`).
   - Prices must be positive floats (`price > 0.0`).
   - File uploads reject directory traversal characters (`../`, `..\`) and reject file extensions outside `.pdf`, `.png`, `.jpg`, `.jpeg`, `.csv`.

---

## 6. Audit Logging & Dual-Entry Stock Movement Ledger

To ensure forensic accountability:
1. **Immutable Inventory Movements Table:**
   Every physical stock change records an immutable row in `inventory_movements`:
   - `movement_id` (Auto-increment PK)
   - `product_id` (Target SKU)
   - `movement_type` (`'POS_SALE'`, `'INVOICE_RECEIPT'`, `'RETURN'`, `'ADJUSTMENT'`)
   - `quantity` (Units moved)
   - `created_at` (Timestamp)
2. **Automated Discrepancy Audits:**
   The `reconcile_sales()` method in `pos_ingestion_service.py` cross-checks total units sold in the financial `sales` table against total outbound units logged in `inventory_movements`. If any manual tampering occurs, the system flags `DISCREPANCY DETECTED`.
