import os, json, datetime
import pandas as pd

def main():
    # Project root detection (assume this script is inside scratch/SmartInventoryDemandPrediction)
    script_path = os.path.abspath(__file__)
    cwd = os.getcwd()
    # Resolve project root by searching for a known marker (e.g., 'README.md')
    root = script_path
    while True:
        if os.path.exists(os.path.join(root, 'README.md')):
            break
        parent = os.path.dirname(root)
        if parent == root:
            root = None
            break
        root = parent
    info = {
        'cwd': cwd,
        'script_path': script_path,
        'project_root': root,
    }
    # Files
    files = {
        'sales': os.path.join(root, 'data', 'processed', 'sales_processed.csv'),
        'inventory': os.path.join(root, 'data', 'processed', 'inventory_processed.csv'),
        'stage10_features': os.path.join(root, 'data', 'processed', 'stage10', 'daily_product_features.csv'),
    }
    for key, path in files.items():
        exists = os.path.isfile(path)
        info[key] = {'path': path, 'exists': exists}
        if exists:
            df = pd.read_csv(path, parse_dates=['date'])
            info[key]['row_count'] = int(len(df))
            max_date = df['date'].max()
            info[key]['max_date'] = str(max_date.date()) if pd.notnull(max_date) else None
            # compute age as of 2026-11-04
            today = datetime.date(2026, 11, 4)
            if pd.notnull(max_date):
                age = (today - max_date.date()).days
                info[key]['age_days'] = age
                info[key]['freshness_status'] = 'STALE' if age > 30 else 'FRESH'
            else:
                info[key]['age_days'] = None
                info[key]['freshness_status'] = 'UNKNOWN'
        else:
            info[key]['row_count'] = None
            info[key]['max_date'] = None
            info[key]['age_days'] = None
            info[key]['freshness_status'] = 'UNAVAILABLE'
    # Inventory per-product latest dates
    if info['inventory']['exists']:
        df_inv = pd.read_csv(files['inventory'], parse_dates=['date'])
        per_product = []
        for pid, sub in df_inv.groupby('product_id'):
            latest = sub['date'].max()
            age = (datetime.date(2026,11,4) - latest.date()).days if pd.notnull(latest) else None
            per_product.append({
                'product_id': pid,
                'latest_date': str(latest.date()) if pd.notnull(latest) else None,
                'age_days': age,
                'freshness_status': 'STALE' if age and age>30 else ('FRESH' if age is not None else 'UNKNOWN')
            })
        info['inventory']['per_product'] = per_product
    print(json.dumps(info, indent=2))

if __name__ == '__main__':
    main()
