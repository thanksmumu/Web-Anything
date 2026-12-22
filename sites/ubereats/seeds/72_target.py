import json
from pathlib import Path


def apply_seed(conn):
    data = json.loads(Path(__file__).with_name('target_landing.json').read_text())
    shop = conn.execute("SELECT id FROM wa_shops WHERE name='Target'").fetchone()[0]
    conn.execute('CREATE TABLE store_departments(shop TEXT, name TEXT, PRIMARY KEY(shop,name))')
    conn.execute('CREATE TABLE store_inventory(shop TEXT, shelf TEXT, product TEXT, PRIMARY KEY(shop,shelf,product))')
    conn.executemany('INSERT INTO store_departments VALUES(?,?)', [(shop, name) for name in data['departments']])
    for shelf, items in data['shelves']:
        for product, path, name, cents, original, badge, stock, pictures in items:
            conn.execute('INSERT OR IGNORE INTO wa_products VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                         (shop, shelf, product, path, name, cents, original, badge, stock, json.dumps(pictures), ''))
            conn.execute('INSERT INTO store_inventory VALUES(?,?,?)', (shop, shelf, product))
