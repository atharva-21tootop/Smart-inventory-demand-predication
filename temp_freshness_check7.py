import pandas as pd, json

def main():
    path = r'C:\Users\kshir\.gemini\antigravity\scratch\SmartInventoryDemandPrediction\data\processed\stage10\daily_product_features.csv'
    try:
        df = pd.read_csv(path, parse_dates=['date'])
        max_date = df['date'].max()
        print(json.dumps({'stage10_max_date': str(max_date.date()) if pd.notnull(max_date) else None}, indent=2))
    except Exception as e:
        print(json.dumps({'error': str(e)}))

if __name__ == '__main__':
    main()
