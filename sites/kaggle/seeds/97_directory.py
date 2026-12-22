import json
from pathlib import Path


def apply_seed(conn):
    source=json.loads(Path(__file__).with_name('directory.json').read_text())
    conn.executescript('''
        CREATE TABLE directory_entries(id INTEGER PRIMARY KEY,section TEXT,position INTEGER,
            title TEXT,meta TEXT,href TEXT,icon TEXT,image TEXT,votes INTEGER,voted INTEGER DEFAULT 0,
            saved INTEGER DEFAULT 0,owned INTEGER DEFAULT 0);
        CREATE TABLE directory_subscriptions(section TEXT PRIMARY KEY);
    ''')
    for section,entries in source['records'].items():
        for position,entry in enumerate(entries):
            href=entry['href']
            if section=='qwen-code':href=href.removesuffix('/comments')
            conn.execute('''INSERT INTO directory_entries(section,position,title,meta,href,icon,image,votes)
                VALUES(?,?,?,?,?,?,?,?)''',(section,position,entry['title'],json.dumps(entry['meta']),href,entry['icon'],entry['image'],entry['votes']))
    for path,info in source['notebooks'].items():
        meta=json.loads(conn.execute('SELECT meta FROM code_books WHERE path=?',(path,)).fetchone()[0])
        version=info.pop('version')
        meta.update(info)
        conn.execute('UPDATE code_books SET meta=?,version=? WHERE path=?',(json.dumps(meta),version,path))
        conn.execute('UPDATE code_versions SET version=? WHERE path=? AND version=1',(version,path))
