import json
from pathlib import Path


def apply_seed(conn):
    folder = Path(__file__).resolve().parents[1] / 'static' / 'wave2_b'
    conn.executescript('''
    CREATE TABLE IF NOT EXISTS zoom_meetings(
      id INTEGER PRIMARY KEY, topic TEXT NOT NULL, day TEXT, start TEXT, minutes INTEGER,
      recurring TEXT, passcode TEXT, waiting INTEGER, invitees TEXT, description TEXT,
      timezone TEXT, personal INTEGER, status TEXT DEFAULT 'upcoming', template INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS zoom_materials(id INTEGER PRIMARY KEY,kind TEXT,title TEXT,content TEXT,
      day TEXT,starred INTEGER DEFAULT 0,trashed INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS zoom_apps(id INTEGER PRIMARY KEY, section TEXT, title TEXT,
      rating TEXT, publisher TEXT, description TEXT, picture TEXT, installed INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS zoom_courses(id INTEGER PRIMARY KEY, section TEXT,title TEXT,
      type TEXT,duration TEXT,picture TEXT,saved INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS zoom_presentations(id INTEGER PRIMARY KEY,title TEXT);
    CREATE TABLE IF NOT EXISTS zoom_promos(id INTEGER PRIMARY KEY,title TEXT,description TEXT,art TEXT);
    CREATE TABLE IF NOT EXISTS zoom_shard_preferences(name TEXT PRIMARY KEY,value TEXT);
    ''')
    for table, columns in [('apps','rating,publisher,description'),('courses','type,duration')]:
        records = json.loads((folder / (table+'.json')).read_text(encoding='utf-8'))
        for number, fields in enumerate(records, 1):
            if not (folder / fields[-1]).is_file():
                fields[-1] = ''
            conn.execute(f'INSERT OR IGNORE INTO zoom_{table}(id,section,title,{columns},picture) VALUES (?'+',?'*len(fields)+')', [number,*fields])
    for number, (title, description, files) in enumerate(json.loads((folder/'banners.json').read_text()),1):
        conn.execute('INSERT OR IGNORE INTO zoom_promos VALUES(?,?,?,?)',(number,title,description,','.join(files)))
    themes = json.loads((folder/'presentation-themes.json').read_text(encoding='utf-8'))
    conn.executemany('INSERT INTO zoom_presentations VALUES(?,?)', enumerate(themes, 1))
    conn.executemany('INSERT OR IGNORE INTO zoom_shard_preferences VALUES(?,?)',
                     [('slides_intro','1'),('market_experience','1'),('clips_alerts','1')])
