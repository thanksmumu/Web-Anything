import json
from pathlib import Path


def apply_seed(conn):
    base = Path(__file__).parent
    conn.execute('CREATE TABLE widget_links(path TEXT PRIMARY KEY, title TEXT, depth INTEGER, parent INTEGER)')
    conn.executemany('INSERT INTO widget_links VALUES(?,?,?,?)',json.loads((base/'widget_links.json').read_text()))
    conn.execute('CREATE TABLE publication_series(id TEXT PRIMARY KEY, data TEXT)')
    for key,series in json.loads((base/'publication_series.json').read_text()).items():
        conn.execute('INSERT INTO publication_series VALUES(?,?)',(key,json.dumps(series)))
        url = '/publications/'+key+'/chart.svg'
        conn.execute('UPDATE wb_posts SET cover=?,photo=?,comments=?,views=?,stamp=? WHERE id=?',
                     (url,url,series['comments'],series['views'],series['stamp'],key))
        conn.execute('UPDATE wa_publications SET image=? WHERE id=?',(url,key))
    key = '3iB9D4Bl'
    path,title,author,cover,boosts,views = conn.execute('SELECT href,title,author,cover,boosts,views FROM wb_posts WHERE id=?',(key,)).fetchone()
    blocks = json.loads((base/'aperture_blocks.json').read_text())
    avatar = conn.execute('SELECT avatar FROM wa_authors WHERE name=?',(author,)).fetchone()
    meta = dict(author=author,pic=avatar[0] if avatar else '',cover=cover,badge='OPEN-SOURCE SCRIPT',stamp='Dec 8',
                description=''.join('\n' if kind=='br' else text for kind,text in blocks if kind!='img'),
                boosts=str(boosts),comments='4',views=views,picked=True,source=True,
                code='\n\n'.join(text for kind,text in blocks if kind=='pine'))
    conn.execute('INSERT OR REPLACE INTO wc_pages(slug,path,title,meta) VALUES(?,?,?,?)',
                 (path.strip('/').split('/')[-1],path.rstrip('/'),title,json.dumps(meta)))
