import json, os
from pathlib import Path
import pandas as pd
from database.db_connection import get_connection

def get_prod_info():
    conn = get_connection()
    conn.read_only = True
    cur = conn.cursor()
    cur.execute('SELECT current_database();')
    db = cur.fetchone()[0]
    cur.execute('SELECT current_user;')
    user = cur.fetchone()[0]
    cur.execute('SHOW transaction_read_only;')
    ro = cur.fetchone()[0]
    # latest sales date
    cur.execute('SELECT MAX(date) FROM sales;')
    max_sales = cur.fetchone()[0]
    # latest inventory date per product
    cur.execute('SELECT product_id, MAX(date) AS latest FROM inventory GROUP BY product_id;')
    inv_rows = cur.fetchall()
    inventory_latest = {row[0]: str(row[1]) for row in inv_rows}
    conn.close()
    # latest date in stage10 features parquet
    stage10_path = Path(__file__).resolve().parents[2] / 'data' / 'processed' / 'stage10' / 'daily_product_features.parquet'
    df_feat = pd.read_parquet(stage10_path)
    df_feat['date'] = pd.to_datetime(df_feat['date']).dt.date
    max_feat = df_feat['date'].max()
    # latest date in stage11 training data (features used for training)
    # Load the model training data by re‑using the data_loader (it reads stage10 + mask)
    from ml.forecasting.data_loader import load_forecasting_dataset
    df, _ = load_forecasting_dataset()
    max_train = df['date'].max()
    return {
        'dbname': db,
        'user': user,
        'read_only': ro,
        'max_sales_date': str(max_sales) if max_sales else None,
        'max_stage10_feature_date': str(max_feat) if max_feat else None,
        'max_stage11_data_date': str(max_train) if max_train else None,
        'inventory_latest_by_product': inventory_latest,
    }

info = get_prod_info()
print('INFO', json.dumps(info))
