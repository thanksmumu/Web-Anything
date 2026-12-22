import json
from pathlib import Path


def apply_seed(conn):
    data = json.loads(Path(__file__).with_name('topics.json').read_text('utf8'))
    conn.execute('CREATE TABLE topic_directory(category TEXT PRIMARY KEY,path TEXT UNIQUE)')
    conn.execute('CREATE TABLE topic_cards(category TEXT,heading TEXT,name TEXT,weekly TEXT,description TEXT,PRIMARY KEY(category,heading,name))')
    conn.executemany('INSERT INTO topic_directory VALUES(?,?)',data['topics'].items())
    records = {item['name']:item for item in data['records']}
    conn.execute('CREATE TABLE directory_only(name TEXT PRIMARY KEY COLLATE NOCASE)')
    for name,item in records.items():
        if conn.execute('INSERT OR IGNORE INTO communities(name,icon) VALUES(?,?)',(name,item['icon'])).rowcount:
            conn.execute('INSERT INTO directory_only VALUES(?)',(name,))
        metadata = dict(name=name,title='r/'+name,icon=item['icon'],description=item['description'],
                        stats=[[item['weekly'],'个周访客']],links=[],rules=[],pins=[],mods=[],banner='')
        conn.execute('INSERT OR IGNORE INTO r_subs(name,metadata) VALUES(?,?)',(name,json.dumps(metadata)))
    for category,groups in data['groups'].items():
        for heading,names in groups.items():
            for name in names:
                item = records[name]
                conn.execute('INSERT OR IGNORE INTO topic_cards VALUES(?,?,?,?,?)',
                             (category,heading,name,item['weekly'],item['description']))
