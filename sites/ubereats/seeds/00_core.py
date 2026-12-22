import json
from pathlib import Path


def apply_seed(conn):
    data = json.loads(Path(__file__).with_name('landing.json').read_text())
    conn.executescript('''
        CREATE TABLE home_stores(title TEXT, href TEXT PRIMARY KEY, image TEXT, eta TEXT, deal TEXT);
        CREATE TABLE home_services(title TEXT, description TEXT, action TEXT, href TEXT PRIMARY KEY, photo TEXT);
        CREATE TABLE home_links(section INTEGER, position INTEGER, title TEXT, href TEXT, PRIMARY KEY(section,position));
        CREATE TABLE landing_brands(slug TEXT PRIMARY KEY, logo TEXT, banner TEXT);
        CREATE TABLE preferences(id INTEGER, address TEXT, mode TEXT, savings INTEGER, language TEXT, promo TEXT, owner TEXT NOT NULL DEFAULT "", PRIMARY KEY(owner,id));
        INSERT INTO preferences(id,address,mode,savings,language,promo) VALUES (1,'','Delivery',1,'English','');
        CREATE TABLE local_addresses(address TEXT, owner TEXT NOT NULL DEFAULT "", PRIMARY KEY(owner,address));
        INSERT INTO local_addresses(address) VALUES ('548 Market St, San Francisco, CA'),('San Francisco, CA'),('Market Street, San Francisco, CA'),('San Francisco Ferry Building, San Francisco, CA');
        CREATE TABLE orders(id INTEGER PRIMARY KEY, store TEXT, address TEXT, status TEXT, fees INTEGER, tip INTEGER, discount INTEGER, rating INTEGER, review TEXT, created TEXT, owner TEXT NOT NULL DEFAULT "");
        CREATE TABLE order_lines(order_id INTEGER, item TEXT, quantity INTEGER, cents INTEGER, instructions TEXT);
        CREATE TABLE reorder_items(item TEXT, quantity INTEGER, cents INTEGER, instructions TEXT, store TEXT, owner TEXT NOT NULL DEFAULT "");
    ''')
    for table,key in [('home_links','popular'),('home_stores','stores'),('home_services','services'),('landing_brands','brands')]:
        fields = ','.join('?' for field in data[key][0])
        conn.executemany(f'INSERT INTO {table} VALUES ({fields})',data[key])
