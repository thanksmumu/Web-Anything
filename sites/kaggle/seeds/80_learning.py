import json
from pathlib import Path


def apply_seed(conn):
    content=json.loads(Path(__file__).with_name('learning.json').read_text())
    conn.execute('CREATE TABLE IF NOT EXISTS lesson_material(position INTEGER PRIMARY KEY,summary TEXT,tutorial TEXT UNIQUE,exercise TEXT)')
    conn.executemany('INSERT OR REPLACE INTO lesson_material VALUES(?,?,?,?)',content['lessons'])
    conn.execute('INSERT OR REPLACE INTO public_guides VALUES(?,?,?)',content['guide'])
