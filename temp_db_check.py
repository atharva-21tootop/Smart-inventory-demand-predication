import json
from database.db_connection import get_connection

def q(dbname=None):
    conn = get_connection(dbname=dbname)
    conn.read_only = True
    cur = conn.cursor()
    cur.execute('SELECT current_database();')
    db = cur.fetchone()[0]
    cur.execute('SELECT current_user;')
    user = cur.fetchone()[0]
    cur.execute('SHOW transaction_read_only;')
    ro = cur.fetchone()[0]
    tables = ['categories','products','inventory','sales','suppliers','customers','promotions','purchase_orders','purchase_invoices','purchase_invoice_items']
    counts = {}
    for t in tables:
        cur.execute(f'SELECT COUNT(*) FROM {t};')
        counts[t] = cur.fetchone()[0]
    conn.close()
    return {'dbname': db, 'user': user, 'ro': ro, 'counts': counts}

prod = q()
test = q('smart_inventory_test')
print('PRODUCTION', json.dumps(prod))
print('TEST', json.dumps(test))
