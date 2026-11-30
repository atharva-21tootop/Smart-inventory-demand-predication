# SmartInventoryDemandPrediction — Dataset and Data Provenance Documentation

## 1. Executive Summary & Provenance Declaration

This document provides complete, transparent data lineage for all datasets utilized within the **SmartInventoryDemandPrediction** platform.

> [!IMPORTANT]
> **Primary Dataset Provenance Declaration:**
> The primary consumer electronics retail dataset utilized for sales analytics, demand forecasting, and inventory replenishment is an **internally generated synthetic dataset** produced by the project's stochastic retail simulation engine ([data_generator/__main__.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/data_generator/__main__.py)).
> It is **NOT** sourced from Kaggle, UCI Machine Learning Repository, or a private real-world retailer. No external public download link exists for the core retail catalog.
> 
> The external commodity pricing dataset utilized in the auxiliary Market Intelligence module is ingested from the **Centre for Economic Data and Analysis (CEDA) Agmarknet API** ([backend/services/ceda_client.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/backend/services/ceda_client.py)).

---

## 2. Complete Data Source Inventory

| Dataset / Table | Source Type | Original Source | Source URL | Local File / Table | Purpose | Real vs Synthetic | Record Count |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :---: |
| **`categories`** | Master Data | `data_generator/catalog.py` | *None (Internal)* | `data/raw_43/categories.csv` / SQL `categories` | Product hierarchy categorization | Synthetic | 5 rows |
| **`products`** | Master Data | `data_generator/catalog.py` | *None (Internal)* | `data/raw_43/products.csv` / SQL `products` | Product catalog, base price, canonical units | Synthetic | 20 rows |
| **`suppliers`** | Master Data | `data_generator/suppliers.py` | *None (Internal)* | `data/raw_43/suppliers.csv` / SQL `suppliers` | Supplier lead times and SLA constraints | Synthetic | 4 rows |
| **`customers`** | Master Data | `data_generator/customers.py` | *None (Internal)* | `data/raw_43/customers.csv` / SQL `customers` | Customer demographic segments | Synthetic | 500 rows |
| **`promotions`** | Master Data | `data_generator/promotions.py` | *None (Internal)* | `data/raw_43/promotions.csv` / SQL `promotions` | Calendar promotion discount windows | Synthetic | 4 rows |
| **`sales`** | Transactional | `data_generator/simulation.py` | *None (Internal)* | `data/raw_43/sales.csv` / SQL `sales` | Historical checkout transaction events | Synthetic | 18,152 rows |
| **`inventory`** | Time-Series | `data_generator/simulation.py` | *None (Internal)* | `data/raw_43/inventory.csv` / SQL `inventory` | Daily SKU stock snapshots & lost sales | Synthetic | 7,300 rows |
| **`purchase_orders`**| Transactional | `data_generator/simulation.py` | *None (Internal)* | `data/raw_43/purchase_orders.csv` / SQL `purchase_orders` | Supplier replenishment orders & delays | Synthetic | 259 rows |
| **`market_prices`** | External REST API | CEDA Agmarknet Portal | `https://api.ceda.ashoka.edu.in/v1/agmarknet` | SQL `market_prices` | Macroeconomic commodity spot tracking | **Real / Semi-Empirical** | 120+ rows |
| **`pos_transactions`**| Ingestion Audit | `backend/services/pos_ingestion_service.py` | *None (Internal)* | SQL `pos_transactions` | Point-of-Sale batch idempotency audit | Synthetic / Operational | Dynamic |
| **`purchase_invoices`**| Document OCR | `frontend/utils/ocr_service.py` | Local Scans / `data/invoices/` | SQL `purchase_invoices` | Scanned supplier invoices and approvals | Semi-Empirical | Dynamic |

---

## 3. Dataset Download Links & API Endpoints

| Data Source | Official / Public URL | Dataset Name | Used in Which Module | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Retail Core Catalog & Sales** | *Internally generated synthetic dataset. No external download URL.* | Synthetic Electronics Retail Dataset | ETL, Analytics, Forecasting, Inventory | Active (Bundled in `data/raw_43/`) |
| **CEDA Agmarknet API** | [https://ceda.ashoka.edu.in/](https://ceda.ashoka.edu.in/) | CEDA Daily Agmarknet Mandi Prices | AI/ML Pipeline -> Operations Center | Active API Integration with Offline Fallback |

### CEDA Agmarknet API Specification
- **Provider:** Centre for Economic Data and Analysis (Ashoka University) / Directorate of Marketing & Inspection (DMI), Government of India.
- **Official Documentation:** `https://ceda.ashoka.edu.in/agmarknet-data/`
- **Endpoint Used in Code:** `https://api.ceda.ashoka.edu.in/v1/agmarknet`
- **HTTP Method:** `GET` with parameters:
  - `commodity`: e.g., `"Wheat"`, `"Rice"`, `"Onion"`, `"Potato"`
  - `state`: e.g., `"Maharashtra"`, `"Delhi"`, `"Punjab"`
  - `limit`: Integer (default 100, max 500)
- **Fields Received:** `commodity`, `state`, `district`, `market`, `date`, `min_price`, `max_price`, `modal_price`, `arrivals`
- **Destination:** Table `market_prices` via `backend/services/market_intelligence_service.py`
- **Resilience:** If the network is unavailable or returns HTTP 429/500, `ceda_client.py` gracefully serves deterministic empirical Agmarknet baseline records.

---

## 4. Synthetic Retail Environment Specification

### 4.1 Why Synthetic Data Was Used
1. **Uncensored Demand Benchmarking:** In real-world retail POS systems, when a product stocks out, unfulfilled demand is censored (unrecorded). Our synthetic engine explicitly tracks `true_demand` alongside `observed_units_sold` and `lost_sales_units`, enabling ground-truth validation of stockout-censored forecasting models.
2. **Academic Reproducibility:** Allows four team members and academic evaluators to run identical, deterministic pipelines anywhere without enterprise non-disclosure agreements (NDAs) or PII privacy concerns.
3. **Controlled Causal Experiments:** Enables controlled stress testing of extreme events (e.g., supplier lead-time inflation by +50%, demand surges of +25%).

### 4.2 Generator Mechanics & Parameters
- **Generator Script:** [data_generator/__main__.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/data_generator/__main__.py)
- **Simulation Engine:** [data_generator/simulation.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/data_generator/simulation.py)
- **Random Seed:** `42` (reproducible seed via `numpy.random.RandomState(42)`)
- **Calendar Coverage:** `2025-01-01` to `2025-12-31` (365 continuous days, zero missing dates)
- **Entities Simulated:**
  - **Products (20 SKUs):** Distributed across High, Medium, and Low popularity tiers with distinct price elasticity coefficients ($E_d \in [-0.8, -2.4]$).
  - **Categories (4):** Audio, Computer Accessories, Monitors & Displays, Storage & Components.
  - **Suppliers (4):** `SUP_A` (Local, 3 days), `SUP_B` (Regional, 5 days), `SUP_C` (National, 7 days), `SUP_D` (Import, 10 days) with stochastic delivery jitter ($\pm 2$ days).
  - **Customers (500):** Segmented into Budget (35%), Mainstream (40%), Premium (15%), Enthusiast (10%).
  - **Promotions (4 seasonal campaigns):** Summer Electronics Sale, Diwali Mega Sale, Black Friday / Cyber Monday, Year-End Clearance.

### 4.3 Key Differences from Real Retail Data
- **Clean Relational Integrity:** Primary/foreign keys contain zero broken references or unparseable corrupted strings.
- **Controlled Shrinkage:** Shrinkage (theft/spoilage) is omitted; inventory deductions strictly equal observed customer purchases.
- **Bounded Lead Times:** Supplier delays follow a truncated normal distribution rather than arbitrary supply chain insolvency.

---

## 5. Schema Definitions & Data Dictionary

### 5.1 Table: `products`
Master catalog definition.

| Column Name | SQL Type | Meaning | Example Value | Category | Forecasting Usability | Leakage Risk |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: |
| `product_id` | `VARCHAR(50)` | Primary Key identifier | `"PROD_001"` | Identifier | Grouping Key | None |
| `product_name` | `VARCHAR(255)` | SKU descriptive title | `"Wireless Headphones"` | Metadata | Display Only | None |
| `category_id` | `INTEGER` | Foreign key to `categories` | `1` | Feature | Categorical Predictor | None |
| `base_price` | `NUMERIC(10,2)`| Baseline retail unit selling price (₹) | `150.00` | Feature | Numeric Predictor | None |
| `cost_price` | `NUMERIC(10,2)`| Procurement unit acquisition cost (₹) | `80.00` | Feature | Valuation Only | None |
| `popularity_class`| `VARCHAR(50)` | Baseline sales volume tier (`HIGH`/`MED`/`LOW`)| `"HIGH"` | Feature | Categorical Predictor | None |
| `demand_pattern_class`| `VARCHAR(50)`| Inherent demand pattern class | `"Weekend-sensitive"`| Feature | Categorical Predictor | None |
| `supplier_id` | `VARCHAR(50)` | Primary replenishing supplier FK | `"SUP_B"` | Metadata | Grouping / ROP | None |
| `stock_unit` | `VARCHAR(50)` | Canonical measurement unit | `"Units"` | Metadata | Unit Normalization | None |

### 5.2 Table: `inventory`
Daily product-level inventory and demand snapshots (20 products $\times$ 365 days = 7,300 rows).

| Column Name | SQL Type | Meaning | Example Value | Category | Forecasting Usability | Leakage Risk |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: |
| `inventory_id` | `SERIAL` | Surrogate auto-increment PK | `142` | Identifier | Excluded | None |
| `product_id` | `VARCHAR(50)` | Product FK reference | `"PROD_001"` | Identifier | Grouping Key | None |
| `date` | `DATE` | Observation timestamp | `2025-06-15` | Metadata | Temporal Split Key | None |
| `opening_stock` | `INTEGER` | Physical on-hand stock at start of day | `120` | Feature | Usable ($T$) | Safe |
| `units_received` | `INTEGER` | Replenishment arrivals received today | `0` | Feature | Usable ($T$) | Safe |
| `true_demand` | `INTEGER` | Latent customer demand appetite | `38` | Target | **Primary Target** | Ground Truth |
| `observed_units_sold`| `INTEGER` | Actual units sold (capped by stock) | `38` | Feature | Usable ($T-1$ only)| **LEAKAGE if at $T$** |
| `lost_sales_units` | `INTEGER` | Unfulfilled demand due to stockout | `0` | Feature | Usable ($T-1$ only)| **LEAKAGE if at $T$** |
| `closing_stock` | `INTEGER` | Physical on-hand stock at end of day | `82` | Feature | **$T-1$ Prior Day Only**| **CRITICAL LEAKAGE if at $T$** |
| `stockout_flag` | `BOOLEAN` | `TRUE` if closing stock reached 0 | `FALSE` | Feature | Usable ($T-1$ only)| Safe at $T-1$ |

### 5.3 Table: `sales`
Granular checkout transactions (18,152 transaction rows).

| Column Name | SQL Type | Meaning | Example Value | Category | Forecasting Usability | Leakage Risk |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: |
| `sale_id` | `VARCHAR(50)` | Unique transaction UUID | `"SALE_00142"` | Identifier | Excluded | None |
| `date` | `DATE` | Transaction date | `2025-03-12` | Metadata | Temporal Aggregation | None |
| `product_id` | `VARCHAR(50)` | Product FK reference | `"PROD_004"` | Identifier | Grouping Key | None |
| `customer_id` | `VARCHAR(50)` | Purchasing customer FK | `"CUST_0089"` | Metadata | Segmentation Only | None |
| `quantity` | `INTEGER` | Units purchased in transaction | `2` | Target Source | Aggregated to Daily Demand | Ground Truth |
| `unit_price` | `NUMERIC(10,2)`| Realized unit price after discounts | `108.00` | Feature | Price Predictor | Safe |
| `discount_applied`| `NUMERIC(4,2)` | Promotional discount rate (0.0 to 1.0) | `0.10` | Feature | Elasticity Predictor | Safe |
| `revenue` | `NUMERIC(10,2)`| Total line revenue ($qty \times unit\_price$) | `216.00` | Target Source | Financial KPI Only | Safe |
| `promotion_id` | `VARCHAR(50)` | Active promotion FK (if applicable) | `"PROMO_002"` | Feature | Indicator Variable | Safe |

---

## 6. Data Preparation, Cleansing & Leakage Prevention

### 6.1 Missing Value & Data Imputation Logic
- **Grid Completeness:** In raw sales data, days with zero sales do not exist as rows. The feature extractor ([ml/features/data_extractor.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/ml/features/data_extractor.py)) enforces a complete Cartesian grid ($20 \text{ products} \times 365 \text{ days} = 7,300 \text{ rows}$). Missing dates are forward-filled with $0$ units sold.
- **Historical Lags ($L_1, L_7, L_{14}, L_{28}$):** Early days (e.g., first 28 days of January) lack sufficient prior history. They are backfilled using expanding window medians to prevent `NaN` model crashes without leaking future distributions.

### 6.2 Target Leakage Prevention Architecture
```
Timeline:            T - 2        T - 1          T (Today)          T + 1 (Target)
Observed Sales:     [14 units]   [18 units]     [22 units] ------> [PREDICT TARGET y]
Features Allowed:   YES          YES            Shifted Lags Only   NO (Future)
Current Day Demand: EXCLUDED     EXCLUDED       STRICTLY EXCLUDED   TARGET
Current Closing Stk:EXCLUDED     EXCLUDED       STRICTLY EXCLUDED   NO
```

1. **Shifted Target Feature Invariant:**
   All rolling features (`demand_rolling_mean_7`, `demand_rolling_std_14`, etc.) and lag features (`demand_lag_1`, `demand_lag_7`) are generated by calling:
   ```python
   df['demand_units'].shift(1).rolling(window=w, min_periods=1).mean()
   ```
   This guarantees that today's demand $y_T$ is **never present in the input feature matrix $X_T$**.
2. **Inventory Precedence:**
   Only `prev_day_closing_stock` ($T-1$) and `opening_stock` ($T$) are passed to the model. Today's `closing_stock` ($T$) is strictly forbidden because it is computed by subtracting sales, which would create a circular reverse-causality identity.
