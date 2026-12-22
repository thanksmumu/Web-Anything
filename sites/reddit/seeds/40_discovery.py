import json
from pathlib import Path


def apply_seed(conn):
    records = json.loads(Path(__file__).with_name('discovery.json').read_text('utf8'))
    conn.execute('CREATE TABLE IF NOT EXISTS discovery(name TEXT PRIMARY KEY,category TEXT,weekly TEXT,description TEXT)')
    for record in records:
        conn.execute('INSERT OR IGNORE INTO discovery VALUES(:name,:category,:weekly,:description)', record)
        conn.execute('INSERT OR IGNORE INTO communities(name,icon) VALUES(:name,:icon)', record)
        metadata = dict(name=record['name'], title='r/'+record['name'], icon=record['icon'],
                        description=record['description'], stats=[[record['weekly'],'个周访客']],
                        links=[], rules=[], pins=[], mods=[], banner='')
        conn.execute('INSERT OR IGNORE INTO r_subs(name,metadata) VALUES(?,?)',
                     (record['name'], json.dumps(metadata)))
