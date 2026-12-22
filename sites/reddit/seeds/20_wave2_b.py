import json
from pathlib import Path


def seed_public_activity(conn):
    author = 'cedar_sketchbook'
    post_id = 'cedar_grid'
    conn.execute('''INSERT OR IGNORE INTO posts(id,community,author,title,url,age,created)
        VALUES(?,?,?,?,?,?,?)''', (post_id, 'CrosswordChef', author,
        'Does anyone keep a paper notebook for the daily crossword?',
        '/user/cedar_sketchbook/comments/cedar_grid/daily_crossword_notebook/',
        '1天前', '2026-12-16T10:00:00'))
    conn.execute('''INSERT OR IGNORE INTO u_entries(post_id,position,pinned,kind)
        VALUES(?,-1,0,'removed')''', (post_id,))
    activity = (
        ('1p8mf3s', 'The second clue felt much easier once I stopped looking for a verb.'),
        ('1wvka8g', 'The calendar helped me find the Sunday grid I missed. Thanks!'),
        ('1nntndn', 'I would love a way to filter for games I can finish on my train ride.'),
        ('ehuffm', 'Does the noise stop if you turn off smooth scrolling in your browser?'),
        ('1p4r9x4', 'I tried the mini over breakfast and ended up sharing it with my sister.'),
        ('1yjcszw', 'I kept my AM4 board and spent the difference on a quieter cooler.'),
        ('1yc23uq', 'Sorting by the last update is useful for finding the newer puzzles.'),
    )
    for index, (target, body) in enumerate(activity, 2):
        key = 'cedar_reply_' + str(index)
        created = f'2026-12-{15-index:02d}T12:00:00'
        age = f'{index+1}天前'
        conn.execute('''INSERT OR IGNORE INTO u_replies
            (id,author,post_id,parent,title,community,body,score,age,created,url,icon,responding,position)
            SELECT ?,?,p.id,'',p.title,p.community,?,?,?,?,
                '/r/'||p.community||'/comments/'||p.id||'/comment/'||?||'/',c.icon,'',?
            FROM posts p JOIN communities c ON c.name=p.community WHERE p.id=?''',
            (key,author,body,index,age,created,key,index,target))
        conn.execute('''INSERT OR IGNORE INTO comments(id,author,post_id,parent_id,body,created,age,score)
            SELECT id,author,post_id,parent,body,created,age,score FROM u_replies WHERE id=?''', (key,))


def apply_seed(conn):
    root = Path(__file__).resolve().parents[1]
    data = json.loads((root / 'static/wave2_b/public.json').read_text('utf8'))
    destinations = json.loads((root / 'static/wave2_b/destinations.json').read_text('utf8'))
    classic = json.loads((root / 'static/wave2_b/classic.json').read_text('utf8'))
    demo = json.loads((root / 'site_config.json').read_text('utf8'))['default_auth']
    data['profiles'][demo['username']] = dict(display=demo['display_name'], karma=1, tenure='1 天')
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS u_saves (
            owner TEXT NOT NULL, kind TEXT NOT NULL, item_id TEXT NOT NULL,
            PRIMARY KEY(owner,kind,item_id));
        CREATE TABLE IF NOT EXISTS u_search_related (
            term TEXT COLLATE NOCASE, name TEXT, position INTEGER, weekly TEXT,
            PRIMARY KEY(term,name));
        CREATE TABLE IF NOT EXISTS u_formats (post_id TEXT PRIMARY KEY, blocks TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS u_profiles (
            name TEXT PRIMARY KEY COLLATE NOCASE, display TEXT, bio TEXT, metadata TEXT,
            wave TEXT, following INTEGER DEFAULT 0, blocked INTEGER DEFAULT 0,
            member INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS u_entries (
            post_id TEXT PRIMARY KEY, position INTEGER, pinned INTEGER,
            kind TEXT, gallery TEXT, links TEXT, icon TEXT);
        CREATE TABLE IF NOT EXISTS u_replies (
            id TEXT PRIMARY KEY, author TEXT COLLATE NOCASE, post_id TEXT, parent TEXT,
            title TEXT, community TEXT, body TEXT, score INTEGER, age TEXT, created TEXT,
            url TEXT, icon TEXT, responding TEXT, position INTEGER, vote INTEGER DEFAULT 0,
            saved INTEGER DEFAULT 0, local INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS u_thread ON u_replies(post_id,parent);
        CREATE TABLE IF NOT EXISTS u_reports (name TEXT PRIMARY KEY, reason TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS u_destinations (label TEXT PRIMARY KEY, url TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS u_crossposts (post_id TEXT PRIMARY KEY, original TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS old_listing (post_id TEXT PRIMARY KEY, position INTEGER,
            flair TEXT, concealed INTEGER, score INTEGER, responses INTEGER, age TEXT);
        CREATE TABLE IF NOT EXISTS old_account (username TEXT PRIMARY KEY, signed_in INTEGER,
            show_flair INTEGER DEFAULT 0);
    ''')
    conn.execute('INSERT OR IGNORE INTO old_account(username,signed_in) VALUES(?,1)', (demo['username'],))
    seed_public_activity(conn)
    extras = json.loads((root/'static/wave2_b/search.json').read_text('utf8'))
    formats = json.loads((root/'static/wave2_b/formats.json').read_text('utf8'))
    conn.executemany('INSERT OR IGNORE INTO u_formats VALUES (?,?)',
                     [(key,json.dumps(blocks)) for key,blocks in formats.items()])
    for position, (name, weekly, icon) in enumerate(extras['communities']):
        conn.execute('INSERT OR IGNORE INTO u_search_related VALUES (?,?,?,?)',
                     (extras['term'],name,position,weekly))
        if icon:
            location = '/static/wave2_b/'+icon
            conn.execute('INSERT OR IGNORE INTO communities(name,icon) VALUES (?,?)',(name,location))
            metadata = dict(name=name,title='r/'+name,description='',icon=location,stats=[[weekly,'个周访客']],
                            links=[],rules=[],pins=[],mods=[],banner='')
            conn.execute('INSERT OR IGNORE INTO r_subs(name,metadata) VALUES (?,?)',(name,json.dumps(metadata)))
    data['profiles'].update(extras['profiles'])
    conn.execute('INSERT OR IGNORE INTO u_crossposts VALUES(?,?)', ('1vkh3ot','1vkgsum'))
    conn.executemany('INSERT OR IGNORE INTO u_destinations VALUES(?,?)', destinations['outbound'].items())
    for post in classic:
        conn.execute('''INSERT OR IGNORE INTO posts(id,author,community,title,score,comment_count,url,created,age)
            VALUES(:id,:author,'buildapc',:title,:score,:comment_count,:url,:created,:age)''', post)
        conn.execute('''INSERT OR IGNORE INTO old_listing VALUES(:id,:position,:flair,:concealed,
            :score,:comment_count,:age)''', post)
    for name, profile in data['profiles'].items():
        conn.execute('''INSERT OR IGNORE INTO u_profiles(name,display,bio,metadata,wave)
            VALUES(?,?,?,?,?)''', (name, profile.pop('display'), profile.pop('bio',''),
                                   json.dumps(profile), data['wave']))
    for post in data['posts']:
        conn.execute('''INSERT OR IGNORE INTO posts(id,author,community,title,body,score,
             comment_count,url,image,created,age,reposts) VALUES(:id,:author,:community,:title,
             :body,:score,:comment_count,:url,:image,:created,:age,:reposts)''', post)
        conn.execute('''INSERT OR IGNORE INTO u_entries VALUES(:id,:position,:pinned,:kind,
            :gallery,:links,:icon)''', dict(post, gallery=json.dumps(post['images']),
                                            links=json.dumps(post['links'])))
    conn.executemany('''INSERT OR IGNORE INTO u_replies(id,author,post_id,parent,title,
        community,body,score,age,created,url,icon,responding,position) VALUES(:id,:author,
        :post_id,:parent,:title,:community,:body,:score,:age,:created,:url,:icon,
        :responding,:position)''', data['comments'])
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if {'r_subs','comments'} <= tables:
        for reply in data['comments']:
            name = reply['community']
            url = destinations['context'][reply['post_id']]
            if url.startswith('/r/'):
                icon = reply['icon'] or '/static/wave2_b/community.svg'
                metadata = dict(name=name, title='r/'+name, icon=icon, description='', stats=[],
                                links=[], rules=[], pins=[], mods=[], banner='')
                conn.execute('INSERT OR IGNORE INTO communities(name,icon) VALUES(?,?)', (name,icon))
                conn.execute('INSERT OR IGNORE INTO r_subs(name,metadata) VALUES(?,?)', (name,json.dumps(metadata)))
                conn.execute('''INSERT OR IGNORE INTO comments(id,post_id,parent_id,author,body,score,age,created)
                    VALUES(:id,:post_id,:parent,:author,:body,:score,:age,:created)''', reply)
            conn.execute('''INSERT OR IGNORE INTO posts(id,community,author,title,url,comment_count,age)
                VALUES(:post_id,:community,'',:title,:target,1,:age)''', dict(reply, target=url))
