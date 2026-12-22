import json
from pathlib import Path


def apply_seed(conn):
    data = json.loads(Path(__file__).with_name('repair.json').read_text())
    conn.executescript('''
        DELETE FROM wa_cities;
        DELETE FROM wc_stores;
        CREATE TABLE product_information(id TEXT PRIMARY KEY, facts TEXT);
        CREATE TABLE related_categories(kind TEXT, name TEXT, path TEXT, PRIMARY KEY(kind,path));
        CREATE TABLE shopping_products(path TEXT PRIMARY KEY, name TEXT, image TEXT);
        CREATE TABLE merchant_links(section TEXT, title TEXT, description TEXT, path TEXT PRIMARY KEY);
        CREATE TABLE merchant_stories(name TEXT PRIMARY KEY, quote TEXT, author TEXT, image TEXT);
        CREATE TABLE merchant_faq(question TEXT PRIMARY KEY, answer TEXT);
        CREATE TABLE merchant_guides(path TEXT PRIMARY KEY, title TEXT, introduction TEXT, sections TEXT);
    ''')
    for key, table in [('cities','wa_cities'),('shops','wa_shops'),('departments','wa_departments'),
                       ('shelves','wa_shelves'),('products','wa_products'),('stores','wc_stores'),
                       ('details','product_information'),('related','related_categories'),('milk','shopping_products'),
                       ('merchant_links','merchant_links'),('stories','merchant_stories'),('faq','merchant_faq')]:
        marks = ','.join('?' for field in data[key][0])
        conn.executemany(f'INSERT OR IGNORE INTO {table} VALUES({marks})', data[key])
    conn.execute("UPDATE merchant_links SET section='Solutions' WHERE title='Integrate your system'")
    conn.execute("UPDATE merchant_links SET section='Business types' WHERE title='Pet stores'")
    conn.execute("UPDATE merchant_links SET section='Resources' WHERE title='Contact us'")
    conn.execute("UPDATE merchant_links SET section='Main' WHERE title='Why Uber'")
    for path,title,introduction,sections in json.loads(Path(__file__).with_name('merchant_guides.json').read_text()):
        conn.execute('INSERT INTO merchant_guides VALUES (?,?,?,?)',(path,title,introduction,json.dumps(sections)))
    for shop, path, name, color, hours, fee, address, rating, logo in data['shops']:
        conn.execute('INSERT INTO wa_settings(shop,notice) VALUES (?,0)', (shop,))
        conn.execute('INSERT INTO discovery VALUES (?,?,?,?,?,?,?,?,?)',
                     (shop,'Grocery','/static/wave2_a/'+logo,0, int(hours.split()[0]) if hours[0].isdigit() else 60,1,199,1,'Convenience Retail '+address))
    conn.execute('CREATE INDEX shop_by_path ON wc_stores(path)')
    conn.execute('CREATE INDEX products_by_name ON wa_products(name)')
    conn.execute('''UPDATE wa_products AS product SET gallery=(SELECT gallery FROM wa_products
                    WHERE name=product.name AND gallery!='[]' LIMIT 1) WHERE gallery='[]' AND EXISTS
                    (SELECT 1 FROM wa_products WHERE name=product.name AND gallery!='[]')''')
    conn.execute("UPDATE wa_products SET badge='17% off',stock='12.6 fl oz' WHERE id='bb50e1ec-49e4-5fd4-80ae-3460dc3065ee'")
    conn.execute("UPDATE wa_products SET stock='Many in stock' WHERE id='0dc8a9f6-7c5f-50a1-9983-ceefc352babb'")
    conn.execute("UPDATE wa_products SET stock='52 fl oz • Kosher • Non-GMO • Many in stock' WHERE id='755968f9-3fae-5223-a481-6bc0d2336dd5'")
