import json
from pathlib import Path


def apply_seed(conn):
    stores = json.loads(Path(__file__).with_name('featured_stores.json').read_text())
    conn.executemany("INSERT INTO collections(kind,href,title,image,eta,deal,rating) VALUES('local',?,?,?,?,?,'')",stores)
