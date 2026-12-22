import json
from pathlib import Path


def apply_seed(conn):
    order = json.loads(Path(__file__).with_name('pickup_order.json').read_text())
    conn.execute('CREATE TABLE pickup_detail(href TEXT PRIMARY KEY,position INTEGER,price INTEGER CHECK(price BETWEEN 1 AND 4))')
    tiers = {1: ('jack in the box', 'dunkin\'', 'taco bell', 'honey donuts', 'jollibee'),
             3: ('wake and late', 'urth caffe', 'yang ban sul lung tang'), 4: ('zinque',)}
    for index, (path, name) in enumerate(conn.execute("SELECT href,title FROM collections WHERE kind='pickup' ORDER BY rowid")):
        position = order.index(path) if path in order else len(order) + index
        price = next((tier for tier, names in tiers.items() if name.lower() in names), 2)
        conn.execute('INSERT INTO pickup_detail VALUES(?,?,?)', (path, position, price))
    conn.execute("UPDATE wa_settings SET notice=1 WHERE shop IN (SELECT id FROM wa_shops WHERE name='MaiSon Flowers LA')")
