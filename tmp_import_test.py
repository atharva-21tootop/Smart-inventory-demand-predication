import sys, os
sys.path.append(os.path.abspath('C:/Users/kshir/.gemini/antigravity/scratch/SmartInventoryDemandPrediction'))
try:
    import frontend.app as app
    print('Import succeeded')
except Exception as e:
    print('Import failed:', e)
