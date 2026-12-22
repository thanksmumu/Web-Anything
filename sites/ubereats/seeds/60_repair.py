import json
from pathlib import Path


def apply_seed(conn):
    data = json.loads(Path(__file__).with_name('repair3.json').read_text())
    conn.executescript('''
        CREATE TABLE merchant_pages(path TEXT PRIMARY KEY,title TEXT,intro TEXT,hero TEXT,images TEXT,blocks TEXT);
        CREATE TABLE brand_cities(brand TEXT,city TEXT,path TEXT PRIMARY KEY);
        CREATE INDEX by_brand ON brand_cities(brand);
        CREATE TABLE brand_questions(brand TEXT PRIMARY KEY,questions TEXT);
        CREATE TABLE shopping_pages(path TEXT PRIMARY KEY,structure TEXT);
        CREATE TABLE shopping_inventory(category TEXT,product TEXT,PRIMARY KEY(category,product));
        CREATE TABLE shopping_tree(name TEXT,path TEXT PRIMARY KEY);
        CREATE TABLE feed_links(title TEXT PRIMARY KEY,path TEXT);
        CREATE TABLE collections(kind TEXT, href TEXT,title TEXT,image TEXT,eta TEXT,deal TEXT,rating TEXT, PRIMARY KEY(kind,href));
        CREATE TABLE restaurant_details(shop TEXT PRIMARY KEY,name TEXT,cover TEXT,reviews TEXT);
    ''')
    for key,table in [('guides','merchant_pages'),('links','merchant_links'),('brand','brand_cities'),
                      ('faq','brand_questions'),('shopping','shopping_pages'),('tree','shopping_tree'),
                      ('feeds','feed_links'),('shops','wa_shops'),('offers','wa_offers'),('collections','collections'),
                      ('shelves','wa_shelves'),('products','wa_products')]:
        marks = ','.join('?' for value in data[key][0])
        conn.executemany(f'INSERT OR IGNORE INTO {table} VALUES({marks})',data[key])
    for shop,path,name,color,hours,fee,address,rating,logo in data['shops']:
        conn.execute('INSERT INTO wa_settings(shop) VALUES(?)',(shop,))
        conn.execute('INSERT INTO discovery VALUES(?,?,?,?,?,?,?,?,?)',
                     (shop,'Grocery','/static/wave2_a/'+logo,0,44,1,199,1,'Home improvement Retail '+address))
    conn.executemany('INSERT OR REPLACE INTO wa_departments VALUES(?,?,?,?)',data['departments'])
    name,cover,reviews=data['restaurant']
    conn.execute("INSERT INTO restaurant_details SELECT id,?,?,? FROM wa_shops WHERE name='Arturos Tacos'",(name,cover,json.dumps(reviews)))
    conn.execute("UPDATE wa_shops SET address='5400 South Main Street, Los Angeles, CA 90037',hours='Open 24 Hours' WHERE name='Arturos Tacos'")
    conn.execute("UPDATE wa_shops SET color='#bb5000' WHERE name='The Home Depot'")
    conn.execute("UPDATE wa_shops SET color='#105c42' WHERE name='Speedway'")
    conn.execute("UPDATE wa_shops SET color='#a30000' WHERE name IN ('Walgreens','Vons')")
    conn.execute("UPDATE wa_shops SET color='#166130' WHERE name='Sprouts Farmers Market'")
    conn.execute("DELETE FROM wa_offers WHERE shop IN (SELECT id FROM wa_shops WHERE name='Gopuff') AND title LIKE '%EBT%'")
    conn.executemany("UPDATE wa_products SET gallery=? WHERE id=? AND gallery='[]'",data['media'])
    conn.executemany("UPDATE wc_stores SET image=? WHERE path=? AND image=''",data['art'])
    conn.execute("UPDATE wa_settings SET notice=1 WHERE shop IN (SELECT id FROM wa_shops WHERE name IN ('7-Eleven','Vons','Dollar Tree','Walgreens','Speedway','Sprouts Farmers Market'))")
    for category,path,name,image in data['inventory']:
        conn.execute('INSERT OR IGNORE INTO shopping_products VALUES(?,?,?)',(path,name,image))
        conn.execute('INSERT OR IGNORE INTO shopping_inventory VALUES(?,?)',(category,path))
    conn.execute("INSERT OR IGNORE INTO shopping_inventory SELECT '/shopping/1-low-fat-milk-2948',path FROM shopping_products WHERE path NOT IN (SELECT product FROM shopping_inventory)")
