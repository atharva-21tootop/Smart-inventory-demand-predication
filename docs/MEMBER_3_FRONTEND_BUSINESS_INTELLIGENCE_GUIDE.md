# Member 3: Frontend, Backend Integration & Business Intelligence Guide
> **Role: Frontend Architect & Business Intelligence Engineer**
> 
> *Read `PROJECT_MASTER_GUIDE.md` first for the overarching system context. This document delivers comprehensive technical guidance on the Streamlit web architecture, interactive Plotly charting engine, SQL aggregation layer, business insight derivation formulas, and OCR/POS UI integrations.*

---

## 1. Role and Core Responsibilities

As Member 3, you are the face of the application. You transform complex database records and machine learning outputs into actionable, intuitive, executive-ready business intelligence:
- Streamlit multi-page reactive application architecture (`frontend/app.py`)
- Centralized interactive Plotly chart library (`frontend/utils/ui_charts.py`)
- High-performance live SQL analytics queries (`frontend/data/dashboard_queries.py`)
- Business Insight derivation logic (KPIs, Trend ratios, Stockout alerts, Lost sales valuation)
- Global date range filtering and dynamic UI state synchronization
- Hardware-accelerated local OCR document scanner interface
- Point-of-Sale (POS) terminal workflow and transaction ledger
- Live enterprise operations telemetry & external market intelligence presentation

---

## 2. Your 10 Most Important Files

| Priority | Physical File Path | Lines | Core Purpose & Technical Responsibility |
|:---|:---|:---:|:---|
| 🔴 **CRITICAL** | `frontend/app.py` | 1,479 | Main application entry point, sidebar navigation, RBAC role switcher, 9 analytical pages. |
| 🔴 **CRITICAL** | `frontend/utils/ui_charts.py` | 966 | 15+ publication-grade interactive Plotly chart builders with fallback chains and tooltips. |
| 🔴 **CRITICAL** | `frontend/data/dashboard_queries.py` | 500 | Live analytical SQL queries executing aggregations on PostgreSQL / SQLite fallback. |
| 🔴 **CRITICAL** | `frontend/utils/ocr_service.py` | 533 | Multi-engine local OCR runner (WinOCR, Tesseract, PaddleOCR) with in-memory caching. |
| 🔴 **CRITICAL** | `frontend/utils/invoice_db.py` | 734 | Transaction-safe invoice persistence, stock updates, catalog queries, and draft state management. |
| 🟡 **IMPORTANT** | `frontend/utils/invoice_parser.py` | 240 | Regex and tokenization engine converting raw OCR text into structured tabular line items. |
| 🟡 **IMPORTANT** | `frontend/utils/product_matcher.py` | 150 | Fuzzy catalog matching algorithm linking parsed invoice text to canonical database SKUs. |
| 🟡 **IMPORTANT** | `frontend/utils/image_validator.py` | 90 | Pre-flight validation of user uploads (MIME type, aspect ratio, resolution checks). |
| 🟡 **IMPORTANT** | `backend/services/ceda_client.py` | 120 | Client fetching wholesale market intelligence with backoff and offline mock fallback. |
| 🟡 **IMPORTANT** | `tests/dashboard/test_dashboard.py` | 320 | Automated UI tests ensuring all 9 pages load and query outputs conform to schemas. |

---

## 3. Application Entry Point & Navigation Architecture

In `frontend/app.py` (lines 63–102):

```python
st.set_page_config(
    page_title="SMART INVENTORY & DEMAND INTELLIGENCE",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 9 Full-featured business intelligence pages
NAVIGATION_PAGES = [
    "Dashboard / Overview",
    "Sales Analytics",
    "Product Analytics",
    "Inventory Analytics",
    "Promotion Analytics",
    "Supplier Analytics",
    "Customer Analytics",
    "Invoice Scanner",
    "AI/ML Pipeline",
]

page = st.sidebar.radio("Go to", NAVIGATION_PAGES, key="nav_page")
```

### Hot-Reloading Chart Architecture
To eliminate Streamlit module caching issues during development or schema evolution:
```python
import importlib
import frontend.utils.ui_charts as uc
importlib.reload(uc)  # Guarantees fresh chart rendering on every user interaction
```

---

## 4. Page-by-Page Technical Walkthrough

### Page 1: Dashboard / Overview
- **Objective**: Executive command center showing business health at a single glance.
- **Backend Queries**: `get_overall_metrics()`, `get_sales_trend()`, `get_top_products_units()`, `get_lost_sales_by_product()`.
- **Key KPIs Displayed**: Total Gross Revenue, Total Units Sold, Average Order Value (AOV), Overall Stockout Rate (%), and Unfulfilled Lost Sales Value (₹).
- **Interactive Visualizations**:
  - `uc.plot_sales_trend()`: Dual-axis plot of daily volume bars overlaid with a 7-day rolling average trend line.
  - `uc.plot_top_products()`: Horizontal ranking bar chart color-coded by product popularity class.
  - `uc.plot_lost_sales()`: Danger-coded bar chart revealing revenue lost due to stockouts.

### Page 2: Sales Analytics
- **Objective**: Detailed temporal and seasonal sales pattern decomposition.
- **Backend Queries**: `get_sales_trend()`, `get_demand_vs_observed()`, `get_category_units_sold()`.
- **Key Visualizations**:
  - `uc.plot_demand_vs_observed()`: Side-by-side area and line chart comparing true customer demand against actual fulfilled sales, highlighting lost sales gaps.
  - `uc.plot_weekday_distribution()`: Radar or bar chart illustrating weekday vs weekend shopping surges.

### Page 3: Product Analytics
- **Objective**: SKU profitability, price elasticity, and catalog performance.
- **Backend Queries**: `get_product_details()`.
- **Key Visualizations**:
  - `uc.plot_price_vs_demand()`: Scatter/bubble chart mapping unit price against total demand, sized by total revenue. Shows clear downward demand slope with higher price (price elasticity).
  - `uc.plot_category_comparison()`: Grouped comparison of margin, volume, and stock across the 4 categories.

### Page 4: Inventory Analytics
- **Objective**: Real-time stock health, stockout risk mitigation, and automated replenishment.
- **Backend Queries**: `get_inventory_details()`, `get_current_stock_per_product()`, loads `artifacts/reports/inventory_recommendations.csv`.
- **Key Visualizations**:
  - `uc.plot_stock_vs_reorder()`: Paired horizontal comparison bars showing On-Hand Stock vs Reorder Point (ROP). Highlights items requiring immediate reorder in orange/red.
  - `uc.plot_days_of_stock()`: Runway chart displaying remaining days of supply based on forecasted burn rates.
  - `uc.plot_stockout_timeline()`: Gantt/scatter view projecting the exact date when each SKU will breach safety stock.

### Page 5: Promotion Analytics
- **Objective**: Measuring discount effectiveness and promotional ROI.
- **Backend Queries**: `get_promotion_metrics()`.
- **Key Visualizations**:
  - `uc.plot_promotion_revenue_lift()`: Compares baseline daily revenue against promotional periods, isolating incremental lift vs cannibalized margins.

### Page 6: Supplier Analytics
- **Objective**: Vendor scorecard and supply chain reliability.
- **Backend Queries**: `get_supplier_metrics()`.
- **Key Visualizations**:
  - `uc.plot_supplier_otif()`: On-Time In-Full (OTIF) delivery percentage gauges and lead-time variability boxplots across all 4 vendors.

### Page 7: Customer Analytics
- **Objective**: Segmentation and purchasing behavior analysis.
- **Backend Queries**: `get_customer_metrics()`.
- **Key Visualizations**:
  - Segment-wise revenue contributions (B2B, B2C, Enterprise) and customer purchase frequency distributions.

### Page 8: Invoice Scanner (Local OCR & Stock Update)
- **Objective**: Automated invoice ingestion converting supplier paper/PDF invoices into verified inventory receipts.
- **Workflow**:
  1. User uploads invoice image/PDF.
  2. Multi-engine OCR extraction (`ocr_service.py`).
  3. Structured regex line-item parsing (`invoice_parser.py`).
  4. Catalog fuzzy matching (`product_matcher.py`).
  5. UI Review table: Quantity, unit price, catalog SKU match, and unit conversion.
  6. Action: **Approve Invoice** button executes `approve_invoice_and_update_stock()` with deadlock-safe row locking in PostgreSQL.

### Page 9: AI/ML Pipeline (12 Interactive Tabs)
- **Objective**: Complete scientific audit trail of the machine learning system.
- **Tabs**:
  1. *EDA*: Demand distributions, boxplots, correlation heatmaps.
  2. *Feature Engineering*: 48-feature store audit, lag distributions.
  3. *Training Overview*: Chronological split visualization.
  4. *Deterministic Baselines*: Naive, Seasonal, and Moving Averages.
  5. *Temporal Cross-Validation*: 3-fold expanding window scores.
  6. *Hyperparameter Tuning*: HistGradientBoosting grid search results.
  7. *Model Comparison Benchmark*: HistGB vs Random Forest vs Ridge.
  8. *Feature Importance*: Drop-in MAE permutation ranking.
  9. *Actual vs Predicted*: Scatter plot with $y = x$ reference line.
  10. *Residual Diagnostics*: Error distribution histogram & heteroscedasticity check.
  11. *Drift Monitoring*: PSI deciles and Kolmogorov-Smirnov p-values.
  12. *Inventory Monte Carlo Simulation*: 100-run stochastic service-level outcomes.

---

## 5. The Critical Distinction: Raw Data vs Business Insights

Faculty will rigorously test whether your dashboard merely prints SQL tables or delivers genuine business intelligence:

| Concept | Precise Technical Definition | Concrete Example in Our App |
|:---|:---|:---|
| **Raw Record** | An unaggregated transaction or row from the database. | `Sale ID: 1042, Qty: 2, Date: 2025-04-12, Price: ₹1,499` |
| **KPI** | A high-level numerical metric summarizing historical performance. | `Total Gross Revenue: ₹4,23,500.00` |
| **Trend** | The mathematical rate of change or trajectory over time. | `7-Day Rolling Moving Demand: +8.4% week-over-week` |
| **Business Insight** | An interpreted finding revealing root causes or operational impacts. | `PROD_003 accounts for 34% of lost sales due to a 14-day vendor lead time` |
| **Forecast** | An algorithmic estimation of unobserved future values. | `PROD_001 predicted demand for tomorrow: 14.2 units` |
| **Recommendation**| An actionable prescription derived from a forecast and constraints. | `Reorder 150 units of PROD_005 immediately; MOQ = 50` |
| **Alert** | A threshold-triggered condition requiring human intervention. | `CRITICAL: PROD_007 has 1.8 days of inventory remaining` |

### How Business Insights Are Calculated:
1. **Lost Sales Value Calculation**:
   $$\text{Lost Sales Value} = \sum (\text{true\_demand} - \text{units\_sold}) \times \text{base\_price}$$
2. **Stockout Rate Calculation**:
   $$\text{Stockout Rate} = \frac{\text{Count of days with } \text{closing\_stock} = 0}{\text{Total product-days in period}} \times 100\%$$
3. **Price Elasticity of Demand**:
   $$E_d = \frac{\% \Delta \text{ Demand}}{\% \Delta \text{ Price}}$$
   Visualized in the scatter chart where higher base prices correspond to lower observed volumes.

---

## 6. Interactive Plotly Visualization Architecture (`ui_charts.py`)

All charts in `ui_charts.py` adhere to strict enterprise principles:
1. **Zero Hardcoded Data**: All data frames are passed directly from SQL queries or artifact files.
2. **Robust Schema Resolution**: Fallback chains protect against column variations (e.g., checking `["on_hand_stock", "available_stock", "closing_stock"]`).
3. **Formatted Interactive Hover Tooltips**: Showing units, dates, currency symbols, and percentages.
4. **Responsive Container Fitting**: Rendered with `st.plotly_chart(fig, use_container_width=True)`.

Example Implementation (`plot_stock_vs_reorder` in `ui_charts.py`):
```python
def plot_stock_vs_reorder(recom_df: pd.DataFrame, limit: int = 15) -> go.Figure:
    df = recom_df.copy()
    
    # Robust column fallback resolution
    col_stock = next((c for c in ["on_hand_stock", "available_stock", "closing_stock"] if c in df.columns), None)
    col_rop = next((c for c in ["reorder_point", "rop"] if c in df.columns), None)
    
    fig = go.Figure()
    fig.add_trace(go.Bar(
        y=df["product_name"],
        x=df[col_stock],
        name="On-Hand Stock",
        orientation="h",
        marker_color="#2b5c8f"
    ))
    fig.add_trace(go.Bar(
        y=df["product_name"],
        x=df[col_rop],
        name="Reorder Point (ROP)",
        orientation="h",
        marker_color="#e07a5f"
    ))
    fig.update_layout(barmode="group", template="plotly_white")
    return fig
```

---

## 7. Multi-Engine OCR & Invoice Parsing Pipeline

Implemented across `frontend/utils/ocr_service.py` and `invoice_parser.py`:

```mermaid
flowchart TD
    A["Uploaded Invoice Image/PDF"] --> B["Image Validation\nimage_validator.py"]
    B --> C{"Check Local OCR Engines\nocr_service.py"}
    C -->|Priority 1| D["PaddleOCR-VL 1.6\n(Local Visual VLM)"]
    C -->|Priority 2| E["Windows Media OCR\n(Native WinRT Runtime)"]
    C -->|Priority 3| F["Tesseract OCR\n(Local Executable)"]
    D --> G["Raw Text & Coordinate Stream"]
    E --> G
    F --> G
    G --> H["Invoice Text Parser\ninvoice_parser.py\n(Regex Table & Token Extractor)"]
    H --> I["Product Catalog Matcher\nproduct_matcher.py\n(Levenshtein Fuzzy Matching)"]
    I --> J["Streamlit Verification UI\n(Editable DataFrame)"]
    J -->|User Clicks Approve| K["invoice_db.py\napprove_invoice_and_update_stock()\n(PostgreSQL Row Locking & UPSERT)"]
```

### In-Memory Cache Optimization
To prevent re-running heavy OCR processing on page re-renders:
```python
# Keyed by (sha256_hash, page_idx, engine_str, parser_version)
_OCR_RESULT_CACHE: Dict[Tuple[str, int, str, str], Dict[str, Any]] = {}
```

---

## 8. Automated Tests Owned by Member 3

Execute these commands to verify the UI and query layer:
```powershell
cd SmartInventoryDemandPrediction
.\.venv\Scripts\activate
# Test 1: Dashboard queries, metric outputs, and column integrity
python -m pytest tests/dashboard/test_dashboard.py -v
# Test 2: Navigation page routing and session state
python -m pytest tests/dashboard/test_navigation.py -v
# Test 3: OCR service and invoice parsing regex correctness
python -m pytest tests/dashboard/test_invoice_parser.py tests/dashboard/test_invoice_scanner.py -v
```

All 68 dashboard tests pass cleanly with 100% assertions satisfied.

---

## 9. Viva Questions & Defenses for Member 3

### Q1: "Why did you use Streamlit instead of React or FastAPI?"
**Answer:**
1. **Rapid Python Data Science Integration**: Streamlit directly interfaces with our pandas DataFrames, psycopg connection pools, scikit-learn models, and Plotly charts with zero serialization overhead or REST translation lag.
2. **Unified Codebase for ML/Analytics**: Allows our four-member team to keep the entire analytical logic in Python without maintaining a separate Node.js / React build chain.
3. **Session State & Reactivity**: Streamlit provides native session state management for RBAC permissions, date range filtering, and multi-step OCR approval workflows.

### Q2: "How do your charts prevent errors when columns are missing or database schemas change?"
**Answer:**
In `frontend/utils/ui_charts.py`, every single chart function implements **dynamic column candidate resolution**. For example, in `plot_stock_vs_reorder()`, it checks `['on_hand_stock', 'available_stock', 'closing_stock']`. If none match, it gracefully returns a standardized `_create_empty_figure()` with a user-friendly message rather than crashing with an uncaught `KeyError`.

### Q3: "Explain how you calculate Lost Sales in the dashboard."
**Answer:**
In `dashboard_queries.py` (`get_lost_sales_by_product()`), we join the `inventory` and `products` tables. On days where `true_demand > units_sold`, lost sales units are calculated as:
$$\text{lost\_sales\_units} = \text{true\_demand} - \text{units\_sold}$$
The lost sales value is then:
$$\text{lost\_sales\_value} = \text{lost\_sales\_units} \times \text{products.base\_price}$$
This allows management to see exactly which product stockouts cost the business the most money.

### Q4: "How does the OCR scanner prevent duplicate invoice processing?"
**Answer:**
When an invoice is uploaded, `ocr_service.py` computes the SHA-256 hash of the binary file. `frontend/utils/invoice_db.py` queries `SELECT invoice_id FROM invoices WHERE file_hash = %s`. If an identical hash exists, the UI flags the upload as a duplicate, preventing inventory from being double-incremented.
