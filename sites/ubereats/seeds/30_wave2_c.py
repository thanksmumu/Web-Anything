import json
from pathlib import Path


def apply_seed(conn):
    source = Path(__file__).resolve().parents[1] / 'static' / 'wave2_c'
    tables = {
        'directory': 'position INTEGER PRIMARY KEY, name TEXT, path TEXT',
        'stores': 'kind TEXT, position INTEGER, section TEXT, title TEXT, path TEXT, image TEXT, offer TEXT, details TEXT, PRIMARY KEY(kind, position)',
        'questions': 'kind TEXT, position INTEGER, question TEXT, answer TEXT, PRIMARY KEY(kind, position)',
        'places': 'name TEXT, path TEXT PRIMARY KEY',
    }
    for table, fields in tables.items():
        rows = json.loads((source / (table + '.json')).read_text(encoding='utf-8'))
        conn.execute(f'CREATE TABLE IF NOT EXISTS wc_{table} ({fields})')
        params = ','.join('?' for _ in rows[0])
        conn.executemany(f'INSERT OR IGNORE INTO wc_{table} VALUES ({params})', rows)
    conn.execute('CREATE INDEX IF NOT EXISTS wc_category_path ON wc_directory(path)')
    conn.execute('CREATE TABLE IF NOT EXISTS wc_membership (id INTEGER, active INTEGER NOT NULL, terms TEXT, owner TEXT NOT NULL DEFAULT "", PRIMARY KEY(owner,id))')
    terms = json.loads((source / 'terms.json').read_text(encoding='utf-8'))
    conn.execute('INSERT OR IGNORE INTO wc_membership(id,active,terms) VALUES (1,0,?)', (terms,))
