import json
from pathlib import Path


def apply_seed(conn):
    cards = json.loads(Path(__file__).with_name('business_types.json').read_text())
    conn.execute('CREATE TABLE merchant_business(path TEXT PRIMARY KEY, title TEXT, image TEXT)')
    conn.executemany('INSERT INTO merchant_business VALUES(?,?,?)', cards)
