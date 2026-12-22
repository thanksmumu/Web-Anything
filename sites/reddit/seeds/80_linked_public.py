import json
from pathlib import Path


def apply_seed(conn):
    data=json.loads(Path(__file__).with_name('linked_public.json').read_text())
    conn.execute('CREATE TABLE doc_paths(path TEXT PRIMARY KEY,section INTEGER NOT NULL)')
    conn.executemany('INSERT INTO doc_paths VALUES(?,?)',data['docs'].items())
    guide=conn.execute("SELECT content FROM wc_guides WHERE path='guides/launch/launch-guide'").fetchone()
    if guide and '/r/Pixelary/' in guide[0]:
        data['communities'].append(dict(name='Pixelary',icon='',banner='',description='',posts=[]))
    for record in data['communities']:
        posts=record.pop('posts')
        record.update(title='r/'+record['name'],links=[],rules=[],pins=[],mods=[],stats=[])
        conn.execute('INSERT OR IGNORE INTO communities(name,icon) VALUES(:name,:icon)',record)
        conn.execute('INSERT OR IGNORE INTO r_subs(name,metadata) VALUES(?,?)',(record['name'],json.dumps(record)))
        for position,post in enumerate(posts):
            conn.execute('''INSERT OR IGNORE INTO posts(id,title,author,community,url,created,score,comment_count,image,body)
                VALUES(:id,:title,:author,:community,:url,:created,:score,:count,:image,:body)''',post)
            conn.execute('INSERT OR IGNORE INTO r_cards VALUES(?,?,?,?,?,?,?,?,?)',
                         (post['id'],position,'','','','image' if post['image'] else 'text',post['image'],'[]',post['body']))
