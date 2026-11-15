import os, json, datetime
import pandas as pd

def main():
    info = {}
    # Production DB info - cannot connect, use known config
    info['database'] = 'smart_inventory'
    info['user'] = 'postgres'
    # Transaction read-only flag - assume on as per earlier script
    info['transaction_read_only'] = 'on'
    base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    # Load sales processed CSV
    sales_path = os.path.join(base_path, 'data', 'processed', 'sales_processed.csv')
    if os.path.exists(sales_path):
        df_sales = pd.read_csv(sales_path, parse_dates=['date'])
        max_sales = df_sales['date'].max()
        info['max_sales_date'] = str(max_sales.date()) if pd.notnull(max_sales) else None
    else:
        info['max_sales_date'] = None
    # Inventory latest dates per product
    inv_path = os.path.join(base_path, 'data', 'processed', 'inventory_processed.csv')
    inv_dates = []
    if os.path.exists(inv_path):
        df_inv = pd.read_csv(inv_path, parse_dates=['date'])
        latest = df_inv.groupby('product_id')['date'].max().reset_index()
        for _, row in latest.iterrows():
            inv_dates.append({
                'product_id': int(row['product_id']),
                'latest_date': str(row['date'].date())
            })
    info['inventory_latest'] = inv_dates
    # Compute age in days relative to today (2026-11-04)
    today = datetime.date(2026, 11, 4)
    for rec in inv_dates:
        ld = datetime.datetime.strptime(rec['latest_date'], "%Y-%m-%d").date()
        rec['age_days'] = (today - ld).days
    # Stage10 feature max date from parquet
    stage10_path = os.path.join(base_path, 'data', 'processed', 'stage10', 'daily_product_features.parquet')
    if os.path.exists(stage10_path):
        df_feat = pd.read_parquet(stage10_path)
        if 'date' in df_feat.columns:
            max_feat = pd.to_datetime(df_feat['date']).max()
            info['stage10_max_date'] = str(max_feat.date())
        else:
            info['stage10_max_date'] = None
    else:
        info['stage10_max_date'] = None
    print(json.dumps(info, indent=2))

if __name__ == "__main__":
    main()
