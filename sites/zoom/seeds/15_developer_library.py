import json
from pathlib import Path


def apply_seed(conn):
    catalog = json.loads(Path(__file__).with_name('developer_library.json').read_text())
    conn.executescript('''
        CREATE TABLE developer_pages(path TEXT PRIMARY KEY, title TEXT, content TEXT);
        CREATE TABLE developer_entries(path TEXT, position INTEGER, title TEXT, category TEXT,
            image TEXT, destination TEXT, content TEXT, PRIMARY KEY(path,position));
        CREATE TABLE developer_operations(product TEXT, position INTEGER, title TEXT, method TEXT,
            endpoint TEXT, category TEXT, details TEXT, PRIMARY KEY(product,position));
    ''')
    for path, page in catalog.items():
        if path.startswith('api'):
            for index, operation in enumerate(page):
                conn.execute('INSERT INTO developer_operations VALUES(?,?,?,?,?,?,?)', (
                    path, index, operation['title'], operation['method'], operation['path'],
                    operation['category'], json.dumps(operation['info'], ensure_ascii=False)))
            continue
        conn.execute('INSERT INTO developer_pages VALUES(?,?,?)', (
            path, page['title'], json.dumps(page.get('body', []), ensure_ascii=False)))
        for index, item in enumerate(page.get('cards', []), 1):
            conn.execute('INSERT INTO developer_entries VALUES(?,?,?,?,?,?,?)', (
                path, index, item['title'], item['label'], item['image'], item['href'],
                json.dumps(item['body'], ensure_ascii=False)))
