import json
from pathlib import Path


def apply_seed(conn):
    links = json.loads(Path(__file__).with_name('public_links.json').read_text())
    conn.execute('CREATE TABLE notebook_forks(version_id INTEGER PRIMARY KEY,path TEXT REFERENCES code_books(path))')
    conn.executemany('INSERT INTO notebook_forks VALUES(?,?)', links['forks'].items())
    conn.execute('CREATE TABLE public_authors(handle TEXT PRIMARY KEY COLLATE NOCASE,display_name TEXT)')
    conn.executemany('INSERT OR IGNORE INTO public_authors VALUES(?,?)', links['people'].items())
    for path, author in conn.execute('SELECT path,author FROM code_books WHERE path NOT LIKE "/code/demo_kaggler/%"'):
        conn.execute('INSERT OR REPLACE INTO public_authors VALUES(?,?)', (path.split('/')[2], author))
    conn.execute('INSERT OR IGNORE INTO public_authors SELECT username,username FROM ranking_people')
