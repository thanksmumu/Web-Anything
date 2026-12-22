import json
from pathlib import Path


def apply_seed(conn):
    data = json.loads((Path(__file__).resolve().parents[1] / 'static/wave2_a/catalog.json').read_text())
    entities = {
        'shops': 'id TEXT PRIMARY KEY, path TEXT, name TEXT, color TEXT, hours TEXT, fee TEXT, address TEXT, rating TEXT, logo TEXT',
        'offers': 'shop TEXT, title TEXT, action TEXT, image TEXT, PRIMARY KEY(shop,title)',
        'departments': 'shop TEXT, name TEXT, path TEXT, image TEXT, PRIMARY KEY(shop,name)',
        'shelves': 'shop TEXT, title TEXT, path TEXT, PRIMARY KEY(shop,title)',
        'products': 'shop TEXT, shelf TEXT, id TEXT, path TEXT, name TEXT, cents INTEGER, original TEXT, badge TEXT, stock TEXT, gallery TEXT, description TEXT, PRIMARY KEY(shop,shelf,id)',
        'cities': 'region TEXT, name TEXT, path TEXT PRIMARY KEY',
    }
    for table, columns in entities.items():
        conn.execute(f'CREATE TABLE IF NOT EXISTS wa_{table} ({columns})')
        marks = ','.join('?' for _ in data[table][0])
        conn.executemany(f'INSERT OR IGNORE INTO wa_{table} VALUES ({marks})', data[table])
    conn.execute('CREATE TABLE IF NOT EXISTS wa_cart (shop TEXT, product TEXT, quantity INTEGER, instructions TEXT, owner TEXT NOT NULL, PRIMARY KEY(owner,shop,product,instructions))')
    conn.execute('CREATE TABLE IF NOT EXISTS wa_favorites (shop TEXT, owner TEXT NOT NULL, PRIMARY KEY(owner,shop))')
    conn.execute('CREATE TABLE IF NOT EXISTS wa_settings (shop TEXT, list TEXT DEFAULT "", notice INTEGER DEFAULT 1, scheduled TEXT DEFAULT "", owner TEXT NOT NULL DEFAULT "", PRIMARY KEY(owner,shop))')
    conn.execute('INSERT OR IGNORE INTO wa_settings(shop) SELECT id FROM wa_shops')
