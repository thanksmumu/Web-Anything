import json
from pathlib import Path


def apply_seed(conn):
    conn.executescript('''
        CREATE TABLE home_items(
            id INTEGER PRIMARY KEY, section TEXT, title TEXT, href TEXT,
            description TEXT, image TEXT, author TEXT, profile TEXT,
            stamp TEXT, comments TEXT, boosts INTEGER, category TEXT,
            boosted INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE home_preferences(name TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE visitor_preferences(visitor TEXT NOT NULL, name TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY(visitor,name));
        INSERT INTO home_preferences VALUES ('language','EN'), ('theme','light');
    ''')
    catalog = json.loads(Path(__file__).with_name('home.json').read_text(encoding='utf8'))
    conn.executemany('''INSERT INTO home_items(section,title,href,description,image,
                     author,profile,stamp,comments,boosts,category)
                     VALUES (?,?,?,?,?,?,?,?,?,?,?)''', catalog)
