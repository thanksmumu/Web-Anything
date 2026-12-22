import json
from pathlib import Path


def apply_seed(conn):
    content = json.loads(Path(__file__).with_name('public_guides.json').read_text())
    conn.execute('CREATE TABLE IF NOT EXISTS public_guides (path TEXT PRIMARY KEY, title TEXT, body TEXT)')
    conn.executemany('INSERT OR REPLACE INTO public_guides VALUES (?,?,?)', content)
    conn.execute('CREATE TABLE IF NOT EXISTS account_preferences (name TEXT PRIMARY KEY, value TEXT)')
    conn.executemany('INSERT OR IGNORE INTO account_preferences VALUES (?,?)', [('Theme','System'),('Notifications','On')])
