import json
from pathlib import Path


def apply_seed(conn):
    if 'owner' not in {row[1] for row in conn.execute('PRAGMA table_info(notifications)')}:
        conn.execute('ALTER TABLE notifications ADD COLUMN owner TEXT')
    conn.execute('''CREATE TABLE IF NOT EXISTS poll_ballots(
        post_id TEXT NOT NULL,owner TEXT NOT NULL,choice INTEGER NOT NULL,
        PRIMARY KEY(post_id,owner))''')
    data = json.loads(Path(__file__).with_name('integration.json').read_text('utf8'))
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS directory_apps(slug TEXT PRIMARY KEY,title TEXT,blocks TEXT);
        CREATE TABLE IF NOT EXISTS mod_mail(id INTEGER PRIMARY KEY,owner TEXT,recipient TEXT,title TEXT,body TEXT);
        CREATE TABLE IF NOT EXISTS discovery_posts(post_id TEXT PRIMARY KEY,kind TEXT,position INTEGER);
    """)
    conn.executemany('INSERT OR IGNORE INTO directory_apps VALUES(?,?,?)', [(slug,title,json.dumps(blocks)) for slug,title,blocks in data['apps']])
    conn.executemany("INSERT OR IGNORE INTO mod_members VALUES('LocalLLaMA',?,'','全部',0,?)", data['members'])
    for name,(icon,weekly) in data['extras'].items():
        conn.execute('INSERT OR IGNORE INTO communities(name,icon) VALUES (?,?)',(name,icon))
        sub = dict(name=name,icon=icon,title='r/'+name,description='',links=[],pins=[],rules=[],stats=[[weekly,'个周访客']],banner='')
        conn.execute('INSERT OR IGNORE INTO r_subs(name,metadata) VALUES(?,?)',(name,json.dumps(sub)))
    for position,row in enumerate(data['cards']):
        if not conn.execute('SELECT 1 FROM communities WHERE name=?',(row['community'],)).fetchone():
            continue
        conn.execute('INSERT OR IGNORE INTO posts(id,title,community,author,body,score,comment_count,url,created,image,age) VALUES(:id,:title,:community,:author,:body,:score,:count,:url,:date,:image,:age)',dict(row,age='19小时前' if row['kind']=='popular' else ''))
        conn.execute('INSERT OR IGNORE INTO discovery_posts VALUES(?,?,?)',(row['id'],row['kind'],position))
    conn.execute("UPDATE posts SET reposts=15 WHERE id='35gir1b7ly7i1'")
