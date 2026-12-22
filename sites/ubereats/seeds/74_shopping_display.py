import json
from pathlib import Path


def apply_seed(conn):
    ordering = json.loads(Path(__file__).with_name('shopping_display_order.json').read_text())
    for category, products in ordering.items():
        current = conn.execute('SELECT product FROM shopping_inventory WHERE category=? ORDER BY rowid', (category,)).fetchall()
        previous = [row[0] for row in current]
        if not set(products).issubset(previous):
            raise ValueError('Inventory missing for ' + category)
        conn.execute('DELETE FROM shopping_inventory WHERE category=?', (category,))
        conn.executemany('INSERT INTO shopping_inventory(category, product) VALUES (?, ?)',
                         [(category, path) for path in dict.fromkeys(products + previous)])
