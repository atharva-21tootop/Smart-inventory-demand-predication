import os, json, datetime
import pandas as pd

def main():
    base = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    features_path = os.path.join(base, 'data', 'processed', 'stage10', 'daily_product_features.csv')
    if os.path.exists(features_path):
        df = pd.read_csv(features_path, parse_dates=['date'])
        max_date = df['date'].max()
        print(json.dumps({'stage10_max_date': str(max_date.date()) if pd.notnull(max_date) else None}, indent=2))
    else:
        print(json.dumps({'error': 'features file not found'}))

if __name__ == '__main__':
    main()
