import json
from pathlib import Path


def apply_seed(conn):
    linked = json.loads(Path(__file__).with_name('linked.json').read_text())
    for item in linked['catalog']:
        conn.execute('INSERT OR IGNORE INTO wb_catalog(href,kind,title,section,details,votes) VALUES(?,?,?,?,?,?)',
                     (item['href'],item['kind'],item['title'],item['section'],json.dumps(item),item.get('votes',0)))
    for topic in linked['topics']:
        conn.execute("INSERT OR IGNORE INTO wb_topics VALUES(:href,:parent,:title,:author,:age,:body,'',0,0,0)",topic)
        conn.execute("UPDATE wc_topics SET body=:body WHERE forum='across' AND title=:title",topic)
    for book in linked['books']:
        path = book['path']
        competition = conn.execute('SELECT title FROM home_pulse WHERE href=?',(path,)).fetchone()[0].split(' · ')[0]
        source = conn.execute("SELECT href FROM wb_catalog WHERE title=? AND kind='competitions'",(competition,)).fetchone()
        if source:
            book.update(competition=competition,sources=[[competition,source[0]]])
        book.update(language='Python',tags=[],subtitle=competition)
        cells = json.dumps([{'kind':'markdown','text':book['title']},{'kind':'code','text':'import pandas as pd'}])
        conn.execute("INSERT OR IGNORE INTO code_books(path,title,author,category,meta,votes,version,cells) VALUES(?,?,?,'Notebooks',?,?,1,?)",
                     (path,book['title'],book['author'],json.dumps(book),book['votes'],cells))
        conn.execute("INSERT OR IGNORE INTO code_versions VALUES(?,1,?,?,'')",(path,book['title'],cells))
    conn.execute('INSERT OR IGNORE INTO home_catalog SELECT path,title FROM code_books')
    conn.execute('INSERT OR IGNORE INTO home_catalog SELECT href,title FROM wb_topics')
    conn.execute('INSERT OR IGNORE INTO home_catalog SELECT href,title FROM wb_catalog')
    conn.execute('CREATE TABLE IF NOT EXISTS competition_entries(href TEXT PRIMARY KEY)')
    conn.execute('CREATE TABLE IF NOT EXISTS rankings(category TEXT,rank INTEGER,username TEXT,joined TEXT,medals TEXT,points TEXT,PRIMARY KEY(category,rank))')
    for category,rows in json.loads(Path(__file__).with_name('rankings.json').read_text()).items():
        conn.executemany('INSERT OR IGNORE INTO rankings VALUES(?,?,?,?,?,?)',
                         [(category,rank,user,joined,medals,points) for rank,tier,user,joined,medals,points in rows])
