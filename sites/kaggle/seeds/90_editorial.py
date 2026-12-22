import json
from pathlib import Path


def apply_seed(conn):
    data=json.loads(Path(__file__).with_name('editorial.json').read_text())
    conn.execute('CREATE TABLE editorial_posts(position INTEGER PRIMARY KEY,path TEXT UNIQUE, published TEXT,title TEXT, author TEXT, summary TEXT, body TEXT)')
    conn.executemany('INSERT INTO editorial_posts VALUES(?,?,?,?,?,?,?)',data['posts'])
    conn.execute('CREATE TABLE ranking_art(name TEXT PRIMARY KEY,asset TEXT)')
    conn.executemany('INSERT INTO ranking_art VALUES(?,?)',data['art'].items())
    conn.execute('CREATE TABLE ranking_people(username TEXT PRIMARY KEY,city TEXT,organization TEXT,portrait TEXT)')
    conn.executemany('INSERT OR IGNORE INTO ranking_people VALUES(?,?,?,?)',data['people'])
    for heading in data['contact_headings']:
        content=json.loads(conn.execute("SELECT content FROM public_pages WHERE path='/contact'").fetchone()[0])
        for block in content['blocks']:
            if block[1]==heading:
                block[0]='heading'
        conn.execute("UPDATE public_pages SET content=? WHERE path='/contact'",(json.dumps(content),))
