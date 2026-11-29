import os
import sys
import pandas as pd
from database.db_connection import get_connection
import decimal
import psycopg
import re
import sqlite3
import time
import threading
from database.local_data import load_local_tables, dataset_path

_LOCAL_FALLBACK = False
_DB_RETRY_AFTER = 0.0
_LOCAL_SQLITE = None
_LOCAL_SQLITE_LOCK = threading.RLock()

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
    try:
        with conn.cursor() as cur:
            cur.execute(query, params)
            if cur.description is not None:
                columns = [col[0] for col in cur.description]
                rows = cur.fetchall()
                df = pd.DataFrame(rows, columns=columns)
                # Convert decimal.Decimal columns to float and date columns to datetime for Streamlit/Altair
                import datetime
                for col in df.columns:
                    if len(df) > 0:
                        non_null = df[col].dropna()
                        if len(non_null) > 0:
                            first_val = non_null.iloc[0]
                            if isinstance(first_val, decimal.Decimal):
                                df[col] = df[col].astype(float)
                            elif isinstance(first_val, (datetime.date, datetime.datetime)) and not isinstance(first_val, pd.Timestamp):
                                df[col] = pd.to_datetime(df[col])
                return df
            return pd.DataFrame()
    finally:
        conn.close()


def _run_local_query(query, params=None):
    """Run dashboard reads against the bundled CSVs when PostgreSQL is down."""
    normalized = re.sub(r"::\s*numeric", "", query, flags=re.IGNORECASE).replace("%s", "?")
    normalized = normalized.replace(
        "SUM(lost_sales_units) / SUM(true_demand)",
        "1.0 * SUM(lost_sales_units) / SUM(true_demand)",
    )
    tables = load_local_tables()
    sqlite_params = []
    for value in params or []:
        if isinstance(value, pd.Timestamp):
            value = value.date().isoformat()
        elif hasattr(value, "isoformat") and not isinstance(value, str):
            value = value.isoformat()
        elif hasattr(value, "item"):
            value = value.item()
        sqlite_params.append(value)

    if "DISTINCT ON (p.product_id)" in query:
        products, categories = tables["products"], tables["categories"]
        inventory = tables["inventory"].copy()
        inventory["date"] = pd.to_datetime(inventory["date"], errors="coerce")
        latest = inventory.sort_values("date").drop_duplicates("product_id", keep="last")
        result = products[["product_id", "product_name", "category_id", "stock_unit"]].merge(
            categories[["category_id", "category_name"]], on="category_id", how="left"
        ).merge(latest, on="product_id", how="left")
        result["latest_inventory_date"] = result["date"]
        result["current_stock"] = result["closing_stock"].fillna(0)
        result["opening_stock"] = result["opening_stock"].fillna(0)
        result["units_received"] = result["units_received"].fillna(0)
        result["stockout_flag"] = result["stockout_flag"].fillna(False)
        age = (pd.Timestamp.now().normalize() - result["date"]).dt.days
        result["stock_status"] = age.map(lambda value: "No Inventory History" if pd.isna(value)
                                         else ("Needs Reconciliation" if value > 30 else "Up to Date"))
        result["days_since_last_record"] = age.astype("Int64")
        return result[["product_id", "product_name", "category_name", "stock_unit",
                       "latest_inventory_date", "current_stock", "opening_stock",
                       "units_received", "stockout_flag", "stock_status", "days_since_last_record"]]

    if "AVG(po.actual_delivery_date - po.order_date)" in query:
        suppliers, orders = tables["suppliers"], tables["purchase_orders"].copy()
        actual = pd.to_datetime(orders["actual_delivery_date"], errors="coerce")
        order_date = pd.to_datetime(orders["order_date"], errors="coerce")
        expected = pd.to_datetime(orders["expected_delivery_date"], errors="coerce")
        orders["actual_lead"] = (actual - order_date).dt.days
        orders["delay"] = (actual - expected).dt.days
        orders["on_time"] = actual.le(expected)
        summary = orders.groupby("supplier_id").agg(
            num_purchase_orders=("purchase_order_id", "count"),
            total_units_ordered=("quantity_ordered", "sum"),
            avg_actual_lead_time=("actual_lead", "mean"),
            avg_delay_days=("delay", "mean"),
            on_time_delivery_rate=("on_time", "mean"),
        ).reset_index()
        result = suppliers.merge(summary, on="supplier_id", how="left")
        return result[["supplier_name", "num_purchase_orders", "total_units_ordered",
                       "nominal_lead_time_days", "avg_actual_lead_time", "avg_delay_days",
                       "on_time_delivery_rate"]].sort_values(
                           "num_purchase_orders", ascending=False, na_position="last").reset_index(drop=True)

    global _LOCAL_SQLITE
    with _LOCAL_SQLITE_LOCK:
        if _LOCAL_SQLITE is None:
            _LOCAL_SQLITE = sqlite3.connect(":memory:", check_same_thread=False)
            for name, frame in tables.items():
                frame.to_sql(name, _LOCAL_SQLITE, index=False, if_exists="replace")
        return pd.read_sql_query(normalized, _LOCAL_SQLITE, params=sqlite_params)


def data_source_status():
    """Report the active source used for dashboard reads."""
    if _LOCAL_FALLBACK:
        return {"mode": "csv", "path": str(dataset_path())}
    return {"mode": "postgres", "path": os.getenv("DB_NAME", "smart_inventory")}

# Ensure project root is in sys.path for imports
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

def get_date_range():
    """Return (min_date, max_date) from sales table or fallback CSV."""
    # PostgreSQL attempt
    try:
        df = run_query("SELECT MIN(date) as min_date, MAX(date) as max_date FROM sales")
        if not df.empty and pd.notnull(df.iloc[0]['min_date']) and pd.notnull(df.iloc[0]['max_date']):
            return pd.to_datetime(df.iloc[0]['min_date']), pd.to_datetime(df.iloc[0]['max_date'])
    except Exception:
        pass
    # CSV fallback
    try:
        csv_path = dataset_path() / 'sales.csv'
        if os.path.exists(csv_path):
            sales_df = pd.read_csv(csv_path)
            if 'date' in sales_df.columns:
                parsed = pd.to_datetime(sales_df['date'], errors='coerce').dropna()
                if not parsed.empty:
                    return parsed.min(), parsed.max()
    except Exception:
        pass
    return None, None

def get_overall_metrics(start_date=None, end_date=None):
    sales_where = "WHERE 1=1"
    inv_where = "WHERE 1=1"
    sales_params = []
    inv_params = []
    if start_date:
        sales_where += " AND date >= %s"
        sales_params.append(start_date)
        inv_where += " AND date >= %s"
        inv_params.append(start_date)
    if end_date:
        sales_where += " AND date <= %s"
        sales_params.append(end_date)
        inv_where += " AND date <= %s"
        inv_params.append(end_date)
    query = f"""
    WITH filtered_sales AS (
        SELECT revenue, quantity, sale_id FROM sales {sales_where}
    ), filtered_inventory AS (
        SELECT lost_sales_units, stockout_flag FROM inventory {inv_where}
    )
    SELECT 
        (SELECT COALESCE(SUM(revenue), 0) FROM filtered_sales) as total_revenue,
        (SELECT COALESCE(SUM(quantity), 0) FROM filtered_sales) as total_units_sold,
        (SELECT COUNT(*) FROM products) as total_products,
        (SELECT COUNT(*) FROM customers) as total_customers,
        (SELECT COUNT(*) FROM filtered_sales) as total_transactions,
        (SELECT COALESCE(SUM(closing_stock), 0) FROM inventory WHERE date = (SELECT MAX(date) FROM inventory)) as current_inventory,
        (SELECT COALESCE(SUM(lost_sales_units), 0) FROM filtered_inventory) as total_lost_sales,
        (SELECT COUNT(*) FROM filtered_inventory WHERE stockout_flag = TRUE) as stockout_product_days
    """
    params = sales_params + inv_params
    return run_query(query, params if params else None)

def get_sales_trend(start_date=None, end_date=None):
    query = """SELECT date, SUM(revenue) as revenue, SUM(quantity) as units_sold, COUNT(sale_id) as transactions FROM sales WHERE 1=1"""
    params = []
    if start_date:
        query += " AND date >= %s"
        params.append(start_date)
    if end_date:
        query += " AND date <= %s"
        params.append(end_date)
    query += " GROUP BY date ORDER BY date"
    return run_query(query, params)

def get_demand_vs_observed(start_date=None, end_date=None):
    where = "WHERE 1=1"
    params = []
    if start_date:
        where += " AND date >= %s"
        params.append(start_date)
    if end_date:
        where += " AND date <= %s"
        params.append(end_date)
    query = f"""
    SELECT 
        SUM(true_demand) as total_true_demand,
        SUM(observed_units_sold) as total_observed_sales,
        SUM(lost_sales_units) as total_lost_sales,
        CASE WHEN SUM(true_demand) > 0 THEN SUM(lost_sales_units)::numeric / SUM(true_demand) ELSE 0 END as lost_sales_rate
    FROM inventory
    {where}
    """
    return run_query(query, params if params else None)

def get_category_units_sold():
    """Retrieve total units sold per category (quantity focus)."""
    query = """
    SELECT c.category_name, COALESCE(SUM(s.quantity), 0) as units_sold
    FROM categories c
    LEFT JOIN products p ON c.category_id = p.category_id
    LEFT JOIN sales s ON p.product_id = s.product_id
    GROUP BY c.category_name
    ORDER BY units_sold DESC
    """
    return run_query(query)


def get_category_revenue():
    """Retrieve total revenue per category (revenue focus)."""
    query = """
    SELECT c.category_name, COALESCE(SUM(s.revenue), 0) as revenue
    FROM categories c
    LEFT JOIN products p ON c.category_id = p.category_id
    LEFT JOIN sales s ON p.product_id = s.product_id
    GROUP BY c.category_name
    ORDER BY revenue DESC
    """
    return run_query(query)

    """Retrieve total units sold per category (quantity focus)."""
    query = """
    SELECT c.category_name, COALESCE(SUM(s.quantity), 0) as units_sold
    FROM categories c
    LEFT JOIN products p ON c.category_id = p.category_id
    LEFT JOIN sales s ON p.product_id = s.product_id
    GROUP BY c.category_name
    ORDER BY units_sold DESC
    """
    return run_query(query)

def get_top_products_units(limit=10):
    """Top products by units sold (quantity)."""
    query = """
    WITH product_sales AS (
        SELECT product_id, SUM(quantity) as units_sold, SUM(revenue) as revenue
        FROM sales
        GROUP BY product_id
    )
    SELECT p.product_name, COALESCE(s.units_sold, 0) as units_sold, COALESCE(s.revenue, 0) as revenue
    FROM products p
    LEFT JOIN product_sales s ON p.product_id = s.product_id
    ORDER BY units_sold DESC
    LIMIT %s
    """
    return run_query(query, [limit])


def get_top_products_revenue(limit=10):
    """Top products by revenue (revenue focus)."""
    query = """
    WITH product_sales AS (
        SELECT product_id, SUM(revenue) as revenue, SUM(quantity) as units_sold
        FROM sales
        GROUP BY product_id
    )
    SELECT p.product_name, COALESCE(s.revenue, 0) as revenue, COALESCE(s.units_sold, 0) as units_sold
    FROM products p
    LEFT JOIN product_sales s ON p.product_id = s.product_id
    ORDER BY revenue DESC
    LIMIT %s
    """
    return run_query(query, [limit])
    """Top products by units sold (quantity)."""
    query = """
    WITH product_sales AS (
        SELECT product_id, SUM(quantity) as units_sold, SUM(revenue) as revenue
        FROM sales
        GROUP BY product_id
    )
    SELECT p.product_name, COALESCE(s.units_sold, 0) as units_sold, COALESCE(s.revenue, 0) as revenue
    FROM products p
    LEFT JOIN product_sales s ON p.product_id = s.product_id
    ORDER BY units_sold DESC
    LIMIT %s
    """
    return run_query(query, [limit])

def get_lost_sales_by_product(limit=10, start_date=None, end_date=None):
    where = "WHERE 1=1"
    params = []
    if start_date:
        where += " AND date >= %s"
        params.append(start_date)
    if end_date:
        where += " AND date <= %s"
        params.append(end_date)
    query = f"""
    WITH product_inventory AS (
        SELECT product_id, SUM(lost_sales_units) as lost_sales_units
        FROM inventory
        {where}
        GROUP BY product_id
    )
    SELECT p.product_name, COALESCE(i.lost_sales_units, 0) as lost_sales_units
    FROM products p
    LEFT JOIN product_inventory i ON p.product_id = i.product_id
    WHERE i.lost_sales_units > 0
    ORDER BY lost_sales_units DESC
    LIMIT %s
    """
    params.append(limit)
    return run_query(query, params)

def get_stockout_overview(start_date=None, end_date=None):
    where = "WHERE 1=1"
    params = []
    if start_date:
        where += " AND date >= %s"
        params.append(start_date)
    if end_date:
        where += " AND date <= %s"
        params.append(end_date)
    query = f"""
    SELECT 
        COUNT(DISTINCT product_id) as products_with_stockouts,
        SUM(CASE WHEN stockout_flag THEN 1 ELSE 0 END) as total_stockout_days,
        SUM(lost_sales_units) as total_lost_sales
    FROM inventory
    {where} AND (stockout_flag = TRUE OR lost_sales_units > 0)
    """
    return run_query(query, params if params else None)

def get_product_details(category=None):
    query = """
    WITH product_sales AS (
        SELECT product_id, SUM(quantity) as units_sold, SUM(revenue) as revenue FROM sales GROUP BY product_id
    ), product_inventory AS (
        SELECT product_id, SUM(lost_sales_units) as lost_sales_units, SUM(CASE WHEN stockout_flag THEN 1 ELSE 0 END) as stockout_days FROM inventory GROUP BY product_id
    )
    SELECT p.product_name, c.category_name, p.base_price,
           COALESCE(s.units_sold, 0) as units_sold,
           COALESCE(s.revenue, 0) as revenue,
           COALESCE(i.lost_sales_units, 0) as lost_sales_units,
           COALESCE(i.stockout_days, 0) as stockout_days
    FROM products p
    LEFT JOIN categories c ON p.category_id = c.category_id
    LEFT JOIN product_sales s ON p.product_id = s.product_id
    LEFT JOIN product_inventory i ON p.product_id = i.product_id
    WHERE 1=1
    """
    params = []
    if category and category != 'All':
        query += " AND c.category_name = %s"
        params.append(category)
    query += " ORDER BY units_sold DESC"
    return run_query(query, params)

def get_inventory_details(start_date=None, end_date=None):
    where = "WHERE 1=1"
    params = []
    if start_date:
        where += " AND i.date >= %s"
        params.append(start_date)
    if end_date:
        where += " AND i.date <= %s"
        params.append(end_date)
    query = f"""
    SELECT p.product_name,
        SUM(i.units_received) as total_received,
        SUM(i.observed_units_sold) as total_observed_sales,
        SUM(i.true_demand) as total_true_demand,
        SUM(i.lost_sales_units) as total_lost_sales,
        SUM(CASE WHEN i.stockout_flag THEN 1 ELSE 0 END) as total_stockout_days
    FROM inventory i
    JOIN products p ON i.product_id = p.product_id
    {where}
    GROUP BY p.product_name
    ORDER BY total_stockout_days DESC
    """
    return run_query(query, params if params else None)

def get_promotion_metrics():
    query = """
    SELECT CASE WHEN promotion_id IS NOT NULL THEN 'During Promotion' ELSE 'No Promotion' END as promo_status,
        SUM(revenue) as total_revenue,
        SUM(quantity) as total_units_sold,
        AVG(quantity) as avg_units_per_transaction,
        COUNT(sale_id) as transaction_count
    FROM sales
    GROUP BY promo_status
    """
    return run_query(query)

def get_supplier_metrics():
    query = """
    SELECT s.supplier_name,
        COUNT(po.purchase_order_id) as num_purchase_orders,
        SUM(po.quantity_ordered) as total_units_ordered,
        s.nominal_lead_time_days,
        AVG(po.actual_delivery_date - po.order_date) as avg_actual_lead_time,
        AVG(po.actual_delivery_date - po.expected_delivery_date) as avg_delay_days,
        COUNT(CASE WHEN po.actual_delivery_date <= po.expected_delivery_date THEN 1 END)::numeric / NULLIF(COUNT(po.purchase_order_id), 0) as on_time_delivery_rate
    FROM suppliers s
    LEFT JOIN purchase_orders po ON s.supplier_id = po.supplier_id
    GROUP BY s.supplier_name, s.nominal_lead_time_days
    ORDER BY num_purchase_orders DESC
    """
    return run_query(query)

def get_customer_metrics():
    query = """
    SELECT c.customer_segment,
        COUNT(DISTINCT c.customer_id) as num_customers,
        COUNT(s.sale_id) as num_orders,
        SUM(s.revenue) as total_revenue
    FROM customers c
    LEFT JOIN sales s ON c.customer_id = s.customer_id
    GROUP BY c.customer_segment
    ORDER BY total_revenue DESC
    """
    return run_query(query)

def get_current_stock_per_product(stale_days: int = 30):
    """Latest inventory per product, flagging stale records."""
    query = """
    SELECT DISTINCT ON (p.product_id)
        p.product_id,
        p.product_name,
        c.category_name,
        COALESCE(p.stock_unit, 'Units') as stock_unit,
        i.date as latest_inventory_date,
        COALESCE(i.closing_stock, 0) as current_stock,
        COALESCE(i.opening_stock, 0) as opening_stock,
        COALESCE(i.units_received, 0) as units_received,
        COALESCE(i.stockout_flag, false) as stockout_flag,
        CASE WHEN i.date IS NULL THEN 'No Inventory History'
             WHEN (CURRENT_DATE - i.date) > %s THEN 'Needs Reconciliation'
             ELSE 'Up to Date' END as stock_status,
        CASE WHEN i.date IS NULL THEN NULL ELSE (CURRENT_DATE - i.date) END as days_since_last_record
    FROM products p
    LEFT JOIN categories c ON p.category_id = c.category_id
    LEFT JOIN inventory i ON p.product_id = i.product_id
    ORDER BY p.product_id, i.date DESC;
    """
    return run_query(query, [stale_days])

def get_stockout_by_product(limit=10, start_date=None, end_date=None):
    """Product stockout days within optional date range."""
    where = "WHERE 1=1"
    params = []
    if start_date:
        where += " AND i.date >= %s"
        params.append(start_date)
    if end_date:
        where += " AND i.date <= %s"
        params.append(end_date)
    query = f"""
    SELECT p.product_name, SUM(CASE WHEN i.stockout_flag THEN 1 ELSE 0 END) as stockout_days
    FROM inventory i
    JOIN products p ON i.product_id = p.product_id
    {where}
    GROUP BY p.product_name
    ORDER BY stockout_days DESC
    LIMIT %s
    """
    params.append(limit)
    return run_query(query, params)

def get_product_units_sold(limit=10, start_date=None, end_date=None):
    """Product units sold within optional date range."""
    where = "WHERE 1=1"
    params = []
    if start_date:
        where += " AND s.date >= %s"
        params.append(start_date)
    if end_date:
        where += " AND s.date <= %s"
        params.append(end_date)
    query = f"""
    SELECT p.product_name, COALESCE(SUM(s.quantity), 0) as units_sold
    FROM sales s
    JOIN products p ON s.product_id = p.product_id
    {where}
    GROUP BY p.product_name
    ORDER BY units_sold DESC
    LIMIT %s
    """
    params.append(limit)
    return run_query(query, params)
