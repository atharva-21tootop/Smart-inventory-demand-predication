# SmartInventoryDemandPrediction — Frontend and Business Insights Guide

## 1. Taxonomy of Information: Beyond Raw Tables

A core requirement from academic evaluators is that the user interface must deliver **actionable business intelligence**, not merely reflect raw database tables.

```
[Raw Data]       -> Transaction rows: "PROD_001 sold 3 units at ₹150 on 2025-06-15"
       |
[KPI Metric]     -> Aggregate summary: "Total Revenue = ₹2,450,120 | Total Units = 18,152"
       |
[Analytical Insight] -> Comparative context: "Sales increased by +14.2% over previous 7-day period; Gaming Headsets drive 34% of margin."
       |
[ML Forecast]    -> Predictive model output: "Expected demand for PROD_001 tomorrow is 36.4 units (95% CI: [30.8, 42.0])"
       |
[Recommendation] -> Prescriptive decision: "Current on-hand stock is 12 units (<= ROP of 57 units). Order 45 units immediately."
       |
[Operational Alert] -> Risk notification: "CRITICAL: Stockout risk within 1.2 days; Supplier lead time is 5 days."
```

---

## 2. Page-by-Page Specifications

### 2.1 Page 1: Dashboard / Overview
- **Purpose:** Executive command center providing immediate visibility into total sales, unfulfilled customer demand, inventory health, and recent transactions.
- **Intended Roles:** All roles (`ADMIN`, `INVENTORY_MANAGER`, `ANALYST`, `READONLY`).
- **Data Displayed & Sources:**
  - Total Revenue (₹), Units Sold, Total Products (20), Total Customers (500).
  - True Demand Breakdown: Observed Sales vs Lost Sales.
  - Daily sales volume trend with 7-day rolling average overlay.
  - Stockout incidents & lost sales volume per SKU.
- **Backend Service / Query:** `get_overall_metrics()`, `get_sales_trend()`, `get_demand_vs_observed()` via [frontend/data/dashboard_queries.py](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/frontend/data/dashboard_queries.py).
- **Interactive Visualizations:**
  - `uc.plot_sales_trend(trend_df)`: Daily volume bars with moving average line.
  - `uc.plot_stockout_lost_sales(lost_df, limit=8)`: Horizontal bar chart highlighting highest unfulfilled demand SKUs.
  - `uc.plot_category_distribution(cat_df)`: Interactive category volume donut chart.
- **Business Insight Calculation:**
  $$\text{Lost Sales Rate} = \frac{\sum \text{lost\_sales\_units}}{\sum \text{true\_demand}} \times 100\%$$
  Reveals the exact percentage of sales opportunity forfeited due to stock depletion.

---

### 2.2 Page 2: Sales Analytics
- **Purpose:** Deep-dive into time-series revenue trends, seasonal patterns, and transaction histories.
- **Intended Roles:** `ADMIN`, `ANALYST`, `INVENTORY_MANAGER`.
- **Key Metrics & Formulas:**
  - Day-of-Week sales volume comparison: Identifies weekend retail shopping lift (Saturday/Sunday sales typically surge by +45% in consumer electronics).
  - Average transaction size ($ATV = \frac{\text{Total Revenue}}{\text{Total Transactions}}$).
- **Interactive Visualizations:** Grouped day-of-week bar distribution and daily revenue time-series.
- **User Actions:** Interactive start/end date range picker filtering transaction history.

---

### 2.3 Page 3: Product Analytics & Price Elasticity
- **Purpose:** Evaluates product catalog velocity and price sensitivity ($E_d$).
- **Intended Roles:** `ADMIN`, `ANALYST`.
- **Key Metrics & Formulas:**
  - Price Elasticity of Demand ($E_d$):
    $$E_d = \frac{\% \Delta Q}{\% \Delta P} = \frac{(Q_2 - Q_1) / Q_1}{(P_2 - P_1) / P_1}$$
  - Distinguishes price-inelastic essential accessories (cables, adapters: $|E_d| < 1$) from price-elastic discretionary luxury items (4K curved displays, gaming rigs: $|E_d| > 1.8$).
- **Interactive Visualizations:**
  - `uc.plot_price_vs_demand(prod_df)`: Bubble scatter plot where X-axis = Unit Price, Y-axis = Demand Volume, and Bubble Size = Total Revenue.

---

### 2.4 Page 4: Inventory Analytics & Replenishment Diagnostics
- **Purpose:** Identifies stockout hazards, displays live on-hand stock, audits stale inventory, and runs Monte Carlo replenishment simulations.
- **Intended Roles:** `ADMIN`, `INVENTORY_MANAGER`.
- **Data Displayed & Sources:**
  - Stock Level vs Reorder Point ($ROP$) comparison.
  - Live PostgreSQL stock per product with stale reconciliation indicators (`> 30` days).
  - 30-day Monte Carlo inventory simulation scenario comparison.
- **Visual Indicators:**
  - **Red Bar Indicator:** Any SKU where $\text{Current Stock} \le ROP$ is automatically rendered in bright Red, signaling immediate replenishment required.
  - **Green Bar Indicator:** Stock is healthy ($> ROP$).
- **Monte Carlo Policy Comparison:**
  - *Conservative Policy (98% SL):* Higher holding costs (₹2,253), virtually zero stockouts (463 lost units).
  - *Balanced Policy (95% SL):* Optimal tradeoff (₹2,231 holding, 480 lost units).
  - *Aggressive / Lean JIT Policy (85% SL):* Lower holding cost, but stockouts triple.

---

### 2.5 Page 5: Promotion Analytics
- **Purpose:** Quantifies sales lift and revenue generation attributable to marketing promotions.
- **Intended Roles:** `ADMIN`, `ANALYST`.
- **Formula:**
  $$\text{Promotional Sales Lift} = \frac{\bar{Q}_{\text{promo}} - \bar{Q}_{\text{regular}}}{\bar{Q}_{\text{regular}}} \times 100\%$$
- **Interactive Visualizations:** Grouped bar chart comparing Promotional Revenue vs Regular Revenue.

---

### 2.6 Page 6: Supplier Analytics
- **Purpose:** Measures supplier fulfillment reliability and lead-time adherence.
- **Intended Roles:** `ADMIN`, `PROCUREMENT_MANAGER`, `ANALYST`.
- **Key Metric (OTIF):**
  $$\text{OTIF Rate (\%)} = \frac{\text{Orders Delivered On-Time \& In-Full}}{\text{Total Orders Placed}} \times 100\%$$
- **Interactive Visualizations:**
  - `uc.plot_supplier_otif(supp_perf)`: Bar chart with a highlighted 95% target SLA benchmark line. Highlights suppliers causing supply chain friction.

---

### 2.7 Page 7: Customer Analytics
- **Purpose:** Segments the 500-customer base by purchasing frequency and lifetime value (LTV).
- **Intended Roles:** `ADMIN`, `ANALYST`.
- **Visuals:** Donut chart of customer distribution across Budget, Mainstream, Premium, and Enthusiast segments.

---

### 2.8 Page 8: Invoice Scanner
- **Purpose:** Web intake interface for uploading and validating vendor invoices.
- **Intended Roles:** `ADMIN`, `INVENTORY_MANAGER`, `PROCUREMENT_MANAGER`.
- **Workflows:**
  - Drag-and-drop invoice upload (PDF, PNG, JPEG).
  - OCR extraction displaying extracted vendor, date, total amount, and line items.
  - Product catalog reconciliation with canonical stock units (`products.stock_unit`).
  - Stale stock audit alert: Prompts the manager to physically count stock if last inventory record exceeds 30 days.
  - Approval commit: Atomic row locking updates PostgreSQL stock tables.

---

### 2.9 Page 9: AI/ML Pipeline & Operations Center
- **Purpose:** Complete academic and operational machine learning management center, structured into **12 dedicated tabs**:
  1. *Dataset Overview:* Schema summary, 20 SKU catalog cards, 365-day calendar grid verification.
  2. *Data Validation:* Automated verification report ([artifacts/reports/data_quality_report.json](file:///c:/Users/Atharva/Downloads/SmartInventoryDemandPrediction/SmartInventoryDemandPrediction/artifacts/reports/data_quality_report.json)).
  3. *Exploratory Analysis (EDA):* Demand distribution, correlation matrix, price scatter, and seasonality plots.
  4. *Feature Engineering:* 48-feature store metadata, data dictionary, zero-leakage mathematical verification.
  5. *Model Comparison:* Grouped benchmark bar chart (Baseline, Ridge, Random Forest, HistGradientBoosting).
  6. *Cross-Validation:* 5-Fold expanding window results table and standard deviation stability metrics.
  7. *Hyperparameter Tuning:* Grid search exploration ledger and optimal parameter set.
  8. *Feature Ablation:* Experiments E1 to E8 quantifying marginal impact of feature families.
  9. *Final Evaluation:* Holdout test metrics (MAE 1.95, WAPE 9.11%, RMSE 2.88, MBE +0.039), actual vs predicted scatter with 45° parity line, residual histogram.
  10. *Explainability:* Top 15 permutation feature importance horizontal bar chart.
  11. *Forecast Inference:* Interactive product dropdown generating next-day demand prediction with 95% confidence intervals ($\hat{y} \pm 1.96 \cdot \text{RMSE}$).
  12. *Model Monitoring:* Kolmogorov-Smirnov test and Population Stability Index (PSI) covariate drift bar chart.
  - *Auxiliary Operations & Integration Center:*
    - CEDA Wholesale Market Intelligence (Agmarknet commodity prices & volatility).
    - POS Transaction Ingestion Center (Idempotent CSV batch upload & sales reconciliation).
    - Database Telemetry & Backups (Connection latency, pool stats, cryptographic backup snapshots).
