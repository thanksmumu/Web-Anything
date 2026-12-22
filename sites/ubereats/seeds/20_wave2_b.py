import json
from pathlib import Path


def apply_seed(conn):
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS meal_plans (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, address TEXT NOT NULL, guests TEXT NOT NULL, owner TEXT NOT NULL DEFAULT ""
        );
        CREATE TABLE IF NOT EXISTS merchant_choices (
            kind TEXT, label TEXT, PRIMARY KEY(kind, label)
        );
        CREATE TABLE IF NOT EXISTS merchant_requests (
            kind TEXT, store TEXT, details TEXT, owner TEXT NOT NULL DEFAULT "", PRIMARY KEY(owner,kind)
        );
        CREATE TABLE IF NOT EXISTS merchant_solutions (
            slug TEXT PRIMARY KEY, title TEXT, summary TEXT, action TEXT
        );
        INSERT OR IGNORE INTO merchant_solutions VALUES
            ('listed','Get listed on Uber Eats','Reach new customers with delivery and pickup options on the Uber Eats app.','Explore Uber Eats'),
            ('direct','Deliver from your channels','Offer same-day delivery from your website, app, or by phone with Uber Direct.','Explore Uber Direct');
    ''')
    folder = Path(__file__).resolve().parents[1] / 'static' / 'wave2_b'
    cuisines = json.loads((folder / 'cuisines.json').read_text())
    types = ['Restaurant', 'Convenience store', 'Grocery store', 'Specialty food store',
             'Liquor store', 'Retail store', 'Flower shop', 'Pet store']
    for kind, options in [('cuisine', cuisines), ('business', types)]:
        conn.executemany('INSERT OR IGNORE INTO merchant_choices VALUES (?,?)',
                         [(kind, label) for label in options])
