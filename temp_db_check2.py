import json, os, sys
from database.db_connection import get_connection

def get_counts(dbname=None):
    conn = get_connection(dbname=dbname)
    conn.read_only = True
    cur = conn.cursor()
    cur.execute('SELECT current_database();')
    dbname_res = cur.fetchone()[0]
    cur.execute('SELECT current_user;')
    user_res = cur.fetchone()[0]
    cur.execute('SHOW transaction_read_only;')
    ro_res = cur.fetchone()[0]
    tables = ['categories','products','inventory','sales','suppliers','customers','promotions','purchase_orders','purchase_invoices','purchase_invoice_items']
    counts = {}
    for t in tables:
        try:
            cur.execute(f'SELECT COUNT(*) FROM {t};')
            counts[t] = cur.fetchone()[0]
        except Exception as e:
            counts[t] = None  # table missing or error
    conn.close()
    return {'dbname': dbname_res, 'user': user_res, 'read_only': ro_res, 'counts': counts}

prod = get_counts()  # defaults to smart_inventory
test = get_counts('smart_inventory_test')
print('PRODUCTION', json.dumps(prod))
print('TEST', json.dumps(test))
