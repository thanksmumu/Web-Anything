import json
from pathlib import Path


def apply_seed(conn):
    conn.execute('CREATE TABLE IF NOT EXISTS wc_ads_logout(owner TEXT PRIMARY KEY)')
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS mod_members (
            community TEXT COLLATE NOCASE, username TEXT, avatar TEXT,
            permissions TEXT, editable INTEGER, joined TEXT,
            PRIMARY KEY (community, username));
        CREATE TABLE IF NOT EXISTS developer_readmes (
            slug TEXT PRIMARY KEY, description TEXT, installations INTEGER, icon TEXT,
            tags TEXT NOT NULL, sections TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS developer_releases (
            slug TEXT PRIMARY KEY, creator TEXT, version TEXT, updated TEXT, avatar TEXT);
        CREATE TABLE IF NOT EXISTS mod_mail (
            id INTEGER PRIMARY KEY, owner TEXT, recipient TEXT, title TEXT, body TEXT);
        CREATE TABLE IF NOT EXISTS chat_contacts (
            handle TEXT PRIMARY KEY COLLATE NOCASE, name TEXT, avatar TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY, contact TEXT COLLATE NOCASE NOT NULL,
            outgoing INTEGER NOT NULL, body TEXT NOT NULL, sent TEXT NOT NULL,
            owner TEXT NOT NULL DEFAULT '', is_read INTEGER DEFAULT 0, reply_to INTEGER REFERENCES chat_messages(id));
        CREATE INDEX IF NOT EXISTS chat_contact_idx ON chat_messages(contact, id);
        CREATE TABLE IF NOT EXISTS submit_drafts (
            username TEXT PRIMARY KEY, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS submit_extras (
            post_id TEXT PRIMARY KEY REFERENCES posts(id), mode TEXT, link TEXT,
            options TEXT, choice INTEGER, video BLOB, mime TEXT);
    ''')
    directory = Path(__file__).resolve().parents[1] / 'static' / 'wave2_c' / 'directory.json'
    catalog = json.loads(directory.read_text(encoding='utf8'))
    guides = json.loads(directory.with_name('guides.json').read_text(encoding='utf8'))
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS wc_guides(path TEXT PRIMARY KEY, label TEXT, content TEXT);
        CREATE TABLE IF NOT EXISTS wc_showcase(category TEXT, title TEXT, byline TEXT,
            image TEXT, destination TEXT PRIMARY KEY, action TEXT);
    ''')
    conn.executemany('INSERT OR IGNORE INTO wc_guides VALUES(?,?,?)',
                     [(path, item['label'], json.dumps(item)) for path,item in guides['docs'].items()])
    conn.executemany('INSERT OR IGNORE INTO wc_showcase VALUES(?,?,?,?,?,?)',guides['rows'])
    for category, title, byline, image, destination, action in guides['rows']:
        if destination.startswith('/r/'):
            name = destination.split('/')[2]
            metadata = dict(name=name, title=title, description=byline, icon=image,
                            stats=[], links=[], rules=[], pins=[], mods=[], banner='')
            conn.execute('INSERT OR IGNORE INTO communities(name,icon) VALUES(?,?)',(name,image))
            conn.execute('INSERT OR IGNORE INTO r_subs(name,metadata) VALUES(?,?)',
                         (name,json.dumps(metadata)))
    portal = json.loads(directory.with_name('portal.json').read_text(encoding='utf8'))
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS developer_catalog(
            slug TEXT PRIMARY KEY,title TEXT,description TEXT,icon TEXT,installations INTEGER);
        CREATE TABLE IF NOT EXISTS developer_content(name TEXT PRIMARY KEY,body TEXT);
        CREATE TABLE IF NOT EXISTS developer_enrollment(owner TEXT PRIMARY KEY,newsletter INTEGER);
        CREATE TABLE IF NOT EXISTS directory_apps(slug TEXT PRIMARY KEY,title TEXT,blocks TEXT);
    ''')
    for item in portal.pop('apps'):
        slug = item['slug']
        conn.execute('INSERT OR IGNORE INTO developer_catalog VALUES(:slug,:title,:description,:icon,:count)',item)
        if slug not in portal:
            continue
        sections = json.dumps(portal.pop(slug))
        conn.execute('INSERT OR IGNORE INTO directory_apps VALUES(?,?,?)',(slug,item['title'],sections))
        conn.execute('INSERT OR IGNORE INTO developer_readmes VALUES(?,?,?,?,?,?)',
                     (slug,item['description'],item['count'],item['icon'],json.dumps(item['tags']),sections))
        conn.execute('INSERT OR IGNORE INTO developer_releases VALUES(?,?,?,?,?)',
                     (slug,item['creator'],item['version'],item['updated'],
                      '/static/wave2_c/fsv.png' if item['creator']=='fsv' else ''))
    conn.executemany('INSERT OR IGNORE INTO developer_content VALUES(?,?)',
                     [(name,json.dumps(value)) for name,value in portal.items()])
    conn.execute('''CREATE TABLE IF NOT EXISTS explore_topics(
        name TEXT PRIMARY KEY, category TEXT, weekly TEXT, description TEXT, icon TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS explore_memberships(
        owner TEXT, name TEXT, joined INTEGER, PRIMARY KEY(owner,name))''')
    for card in json.loads(directory.with_name('explore.json').read_text(encoding='utf8')):
        name, category, weekly, description, icon = card
        conn.execute('INSERT OR IGNORE INTO explore_topics VALUES(?,?,?,?,?)',card)
        conn.execute('INSERT OR IGNORE INTO communities(name,icon) VALUES(?,?)',(name,icon))
        metadata = dict(name=name, title='r/'+name, icon=icon, description=description,
                        stats=[[weekly,'个周访客']], links=[], rules=[], pins=[], mods=[], banner='')
        conn.execute('INSERT OR IGNORE INTO r_subs(name,metadata) VALUES(?,?)',
                     (name,json.dumps(metadata)))
    conn.executemany('INSERT OR IGNORE INTO developer_releases VALUES(?,?,?,?,?)', [
        ('admin-tattler', 'shiruken', '0.9.8', 'Dec 15, 2026', '/static/wave2_c/shiruken.png'),
        ('bot-bouncer', 'fsv', '1.37.42', 'Dec 9, 2026', '/static/wave2_c/fsv.png'),
        ('stylome-ai-detection', 'WithoutReason1729', '0.0.17', 'Dec 4, 2026', ''),
    ])
    conn.executemany('INSERT OR IGNORE INTO developer_readmes VALUES(?,?,?,?,?,?)', [
        (slug, description, count, icon, json.dumps(tags), json.dumps(sections))
        for slug, description, count, icon, tags, sections in catalog['apps']
    ])
    conn.executemany("INSERT OR IGNORE INTO mod_members VALUES('CrosswordChef',?,?,'全部',0,?)", [
        ('drumcodedesign', '/static/wave2_c/f688b220a38f4ee3c4bfedf0.jpg', '2025-11-28T02:40'),
        ('simeht', '/static/wave2_c/1580ff203bad6f89059b881f.jpg', '2025-12-19T22:33'),
        ('crosswordchef', '/static/wave2_c/a782b756104e1dc4c8a61260.png', '2025-12-20T00:50'),
    ])
    conn.executemany("INSERT OR IGNORE INTO mod_members VALUES('DailyGrid',?,?,'全部',0,?)", [
        ('YanTsab', '/static/wave2_c/8f042bf347838133dc1eb622.jpg', '2025-09-03T01:04'),
        ('word-strands', '/static/wave2_c/7442b1f96974c61399b2a223.png', '2025-09-10T03:33'),
        ('RedditWordGames', '/static/wave2_c/3c817b48c7d2ecc87ff234ef.png', '2025-10-10T14:21'),
    ])
    conn.executemany("INSERT OR IGNORE INTO mod_members VALUES('LocalLLaMA',?,?,?,0,?)",
                     catalog['moderators'])
    conn.executemany("UPDATE mod_members SET avatar=? WHERE community='LocalLLaMA' AND username=? AND avatar=''",
                     [(row[1], row[0]) for row in catalog['moderators']])
    conn.execute('''INSERT OR IGNORE INTO mod_members VALUES(?,?,?,?,?,?)''',
                 ('Business_in_China', 'Great-Beautiful-6383', '/static/wave2_c/mod.png',
                  '全部', 0, '2025-01-06T09:54'))
    conn.executemany('INSERT OR IGNORE INTO chat_contacts VALUES(?,?,?)', [
        ('t2_1injic1ptj', 'MetaforDevelopers', '/static/wave2_c/meta.webp'),
        ('HarborKite_42', 'HarborKite_42', ''),
    ])
    conn.execute('''INSERT OR IGNORE INTO chat_messages(id,contact,outgoing,body,sent)
                    VALUES(1,'HarborKite_42',0,?,?)''',
                 ('你推荐的那套装机配置很实用，谢谢！最后选了哪款机箱？', '2026-12-16T18:48:00+08:00'))
