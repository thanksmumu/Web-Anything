import json
from pathlib import Path


def apply_seed(conn):
    records = json.loads(Path(__file__).with_name('public_pages.json').read_text())
    conn.execute('CREATE TABLE IF NOT EXISTS public_pages (path TEXT PRIMARY KEY, title TEXT, content TEXT)')
    conn.execute('CREATE TABLE IF NOT EXISTS public_team (position INTEGER PRIMARY KEY, name TEXT, role TEXT, bio TEXT, portrait TEXT)')
    for record in records:
        conn.execute('INSERT OR REPLACE INTO public_pages VALUES(?,?,?)', (record['path'], record['title'], json.dumps(record['content'])))
        for position, member in enumerate(record.get('team', [])):
            conn.execute('INSERT OR REPLACE INTO public_team VALUES(?,?,?,?,?)', (position,*member))
