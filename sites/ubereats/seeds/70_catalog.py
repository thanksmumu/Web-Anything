import json
from pathlib import Path


def apply_seed(conn):
    data = json.loads(Path(__file__).with_name('repair4.json').read_text())
    conn.executescript('''
        CREATE TABLE countries(name TEXT, path TEXT PRIMARY KEY);
        CREATE TABLE shopping_groups(category TEXT PRIMARY KEY, groups_json TEXT);
        CREATE TABLE shopping_details(path TEXT PRIMARY KEY, price TEXT, unit TEXT, gallery TEXT, related TEXT);
        CREATE TABLE store_variants(product TEXT PRIMARY KEY, size TEXT, path TEXT);
    ''')
    conn.executemany('INSERT INTO countries VALUES(?,?)', data['countries'])
    for category, groups in data['groups'].items():
        conn.execute('INSERT INTO shopping_groups VALUES(?,?)', (category, json.dumps(groups)))
        for group in groups:
            conn.executemany('INSERT OR IGNORE INTO shopping_tree VALUES(?,?)', group)
    for item in data['details']:
        conn.execute('INSERT INTO shopping_details VALUES(?,?,?,?,?)',
                     (item['path'], item['price'], item['unit'], json.dumps(item['pictures']), json.dumps(item['related'])))
        conn.execute('UPDATE shopping_products SET image=? WHERE path=?', (item['pictures'][0], item['path']))
    variant = data['variant']
    large_id = variant['path'].split('/')[-1]
    small = conn.execute('SELECT shop, id, path FROM wa_products WHERE id=?', ('bb50e1ec-49e4-5fd4-80ae-3460dc3065ee',)).fetchone()
    conn.execute('INSERT INTO wa_products VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                 (small[0], 'Conditioner', large_id, variant['path'], variant['name'], variant['cents'], '', '',
                  variant['unit'], json.dumps(variant['pictures']), variant['facts']['description']))
    conn.execute('INSERT INTO product_information VALUES(?,?)', (large_id, json.dumps(variant['facts'])))
    conn.executemany('INSERT INTO store_variants VALUES(?,?,?)', [(small[1], '12.6 Ounces', small[2]),
                                                                  (large_id, '26.5 Ounces', variant['path'])])
    for product_id, store in [('1cdd31f4-e449-549d-91d4-8eb6fa4d8f31', 'Ralphs'),
                              ('14f924a3-ee16-5611-bbd5-94fc2fc4004f', 'Sprouts Farmers Market')]:
        product = conn.execute('''SELECT p.name, p.image, d.price, d.unit FROM shopping_products p
            JOIN shopping_details d ON d.path=p.path WHERE p.path=?''', ('/product/b/'+product_id,)).fetchone()
        shop = conn.execute('SELECT id,path FROM wa_shops WHERE name=?', (store,)).fetchone()
        cents = int(product[2].split('$')[-1].replace('.', ''))
        conn.execute('INSERT INTO wa_products VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                     (shop[0], 'Milk', product_id, shop[1]+'/'+product_id, product[0], cents, '', '', product[3],
                      json.dumps([product[1]]), ''))
