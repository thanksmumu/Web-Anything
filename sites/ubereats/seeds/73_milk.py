import json
from pathlib import Path


def apply_seed(conn):
    catalog = json.loads(Path(__file__).with_name('milk_assortment.json').read_text())
    parent = '/shopping/1-low-fat-milk-2948'
    child = '/shopping/flavored-1-low-fat-milk-2949'
    structure = json.loads(conn.execute('SELECT structure FROM shopping_pages WHERE path=?', (parent,)).fetchone()[0])
    structure['crumbs'].append(['1% Low Fat Milk', parent])
    structure['related'] = [['Plain 1% Low Fat Milk', '/shopping/plain-1-low-fat-milk-2950']]
    structure['children'] = []
    structure['questions'] = []
    conn.execute('INSERT OR REPLACE INTO shopping_pages VALUES(?, ?)', (child, json.dumps(structure)))
    conn.execute('INSERT OR REPLACE INTO shopping_groups SELECT ?, groups_json FROM shopping_groups WHERE category=?', (child, parent))
    for category, products in catalog.items():
        previous = conn.execute('SELECT product FROM shopping_inventory WHERE category=? ORDER BY rowid', (category,)).fetchall()
        conn.execute('DELETE FROM shopping_inventory WHERE category=?', (category,))
        conn.executemany('INSERT OR IGNORE INTO shopping_products VALUES(?,?,?)', products)
        conn.executemany('INSERT OR IGNORE INTO shopping_inventory VALUES(?,?)', [(category, item[0]) for item in products + previous])
