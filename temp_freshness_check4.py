import os, json, datetime
import pandas as pd
import psycopg2
from psycopg2.extras import RealDictCursor

def get_db_connection():
    # Read connection details from config if exists, else default placeholders
    # Assuming environment variables are set for DB connection
    conn = psycopg2.connect(
        dbname=os.getenv('POSTGRES_DB', 'smart_inventory'),
        user=os.getenv('POSTGRES_USER', 'postgres'),
        password=os.getenv('POSTGRES_PASSWORD', ''),
        host=os.getenv('POSTGRES_HOST', 'localhost'),
        port=os.getenv('POSTGRES_PORT', '5432')
    )
    conn.autocommit = True
    return conn

def run_query(conn, sql):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql)
        return cur.fetchone()

def main():
    conn = get_db_connection()
    info = {}
    # Verify production DB
    info['database'] = conn.get_dsn_parameters().get('dbname')
    info['user'] = conn.get_dsn_parameters().get('user')
    # Check transaction read only
    ro = run_query(conn, "SHOW transaction_read_only;")
    info['transaction_read_only'] = ro['transaction_read_only'] if ro else 'unknown'
    # Max sales date
    max_sales = run_query(conn, "SELECT MAX(date) AS max_date FROM sales;")
    info['max_sales_date'] = str(max_sales['max_date']) if max_sales and max_sales['max_date'] else None
    # Inventory latest dates per product
    inv_dates = []
    with conn.cursor() as cur:
        cur.execute("SELECT product_id, MAX(date) AS latest_date FROM inventory GROUP BY product_id;")
        for row in cur.fetchall():
            inv_dates.append({'product_id': row[0], 'latest_date': str(row[1])})
    info['inventory_latest'] = inv_dates
    # Compute age in days relative to today (2026-11-04)
    today = datetime.date(2026, 11, 4)
    for rec in inv_dates:
        ld = datetime.datetime.strptime(rec['latest_date'], "%Y-%m-%d").date()
        rec['age_days'] = (today - ld).days
    # Stage10 feature max date (parquet file)
    stage10_path = os.path.join('data','processed','stage10','daily_product_features.parquet')
    if os.path.exists(stage10_path):
        df_feat = pd.read_parquet(stage10_path)
        max_feat = df_feat['date'].max()
        info['stage10_max_date'] = str(max_feat)
    else:
        info['stage10_max_date'] = None
    # Output JSON
    print(json.dumps(info, indent=2))

if __name__ == "__main__":
    main()
