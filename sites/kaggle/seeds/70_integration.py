import json
from pathlib import Path


def apply_seed(conn):
    data = json.loads(Path(__file__).with_name('integration.json').read_text())
    for href, fields in data['catalog'].items():
        details = json.loads(conn.execute('SELECT details FROM wb_catalog WHERE href=?', (href,)).fetchone()[0])
        details.update(fields)
        if href == '/datasets/uciml/iris':
            rows = json.loads(conn.execute("SELECT content FROM wb_public_data WHERE name='iris'").fetchone()[0])
            details['preview'] = [details['preview'][0]] + rows
        conn.execute('UPDATE wb_catalog SET details=? WHERE href=?', (json.dumps(details), href))
    for path, resource in data['resources'].items():
        conn.execute('INSERT OR REPLACE INTO competition_resources VALUES(?,?)', (path, json.dumps(resource)))
    for name, payload in data['extras'].items():
        conn.execute('INSERT OR REPLACE INTO wb_public_data VALUES(?,?)', (name, json.dumps(payload)))
