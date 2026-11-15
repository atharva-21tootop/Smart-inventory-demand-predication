import os, json, datetime
import pandas as pd

def main():
    base = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    inv_path = os.path.join(base, 'data', 'processed', 'inventory_processed.csv')
    sales_path = os.path.join(base, 'data', 'processed', 'sales_processed.csv')
    stage10_path = os.path.join(base, 'data', 'processed', 'stage10', 'daily_product_features.csv')
    info = {}
    # sales max date
    if os.path.exists(sales_path):
        df_sales = pd.read_csv(sales_path, parse_dates=['date'])
        max_sales = df_sales['date'].max()
        info['max_sales_date'] = str(max_sales.date()) if pd.notnull(max_sales) else None
    else:
        info['max_sales_date'] = None
    # inventory latest per product
    inv_dates = []
    if os.path.exists(inv_path):
        df_inv = pd.read_csv(inv_path, parse_dates=['date'])
        latest = df_inv.groupby('product_id')['date'].max().reset_index()
        for _, row in latest.iterrows():
            inv_dates.append({
                'product_id': str(row['product_id']),
                'latest_date': str(row['date'].date())
            })
    info['inventory_latest'] = inv_dates
    # compute age days relative to 2026-11-04
    today = datetime.date(2026, 11, 4)
    for rec in inv_dates:
        ld = datetime.datetime.strptime(rec['latest_date'], "%Y-%m-%d").date()
        rec['age_days'] = (today - ld).days
    # stage10 max date
    if os.path.exists(stage10_path):
        df_feat = pd.read_csv(stage10_path, parse_dates=['date'])
        max_feat = df_feat['date'].max()
        info['stage10_max_date'] = str(max_feat.date()) if pd.notnull(max_feat) else None
    else:
        info['stage10_max_date'] = None
    print(json.dumps(info, indent=2))

if __name__ == '__main__':
    main()
