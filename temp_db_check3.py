import json
from database.db_connection import get_connection

def inspect_db(dbname=None):
    conn = get_connection(dbname=dbname)
    conn.read_only = True
    cur = conn.cursor()
    # DB identity
    cur.execute('SELECT current_database();')
    db_name = cur.fetchone()[0]
    cur.execute('SELECT current_user;')
    user = cur.fetchone()[0]
    cur.execute('SHOW transaction_read_only;')
    ro = cur.fetchone()[0]
    # get list of tables in public schema
    cur.execute("""
        SELECT table_name FROM information_schema.tables
        WHERE table_schema='public' AND table_type='BASE TABLE';
    """)
    tables = [row[0] for row in cur.fetchall()]
    # known tables we care about
    known = ['categories','products','inventory','sales','suppliers','customers','promotions','purchase_orders','purchase_invoices','purchase_invoice_items']
    counts = {}
    for t in known:
        if t in tables:
            cur.execute(f'SELECT COUNT(*) FROM {t};')
            counts[t] = cur.fetchone()[0]
        else:
            counts[t] = None
    conn.close()
    return {
        'dbname': db_name,
        'user': user,
        'read_only': ro,
        'tables_present': tables,
        'counts': counts
    }

prod = inspect_db()
test = inspect_db('smart_inventory_test')
print('PRODUCTION', json.dumps(prod))
print('TEST', json.dumps(test))
