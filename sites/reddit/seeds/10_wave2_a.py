import json
from pathlib import Path


def apply_seed(conn):
    data = json.loads((Path(__file__).resolve().parents[1] / 'static/wave2_a/public.json').read_text('utf-8'))
    additions = json.loads((Path(__file__).resolve().parents[1] / 'static/wave2_a/repair.json').read_text('utf-8'))
    discussion = json.loads((Path(__file__).resolve().parents[1] / 'static/wave2_a/discussion.json').read_text('utf-8'))
    continuation = json.loads((Path(__file__).resolve().parents[1] / 'static/wave2_a/continuation.json').read_text('utf-8'))
    data['subs'].update(continuation['subs'])
    data['posts'].extend(continuation['posts'])
    additions['lists'].update(continuation['docs'])
    additions['comments'].update(discussion['comments'])
    additions['lists'].update(discussion['documents'])
    data['ads'].update(discussion['ads'])
    data['ads'].update(continuation['ads'])
    captures = json.loads((Path(__file__).resolve().parents[1] / 'static/wave2_a/communities.json').read_text('utf-8'))
    data['subs'].update(captures['subs'])
    data['posts'].extend(captures['posts'])
    additions['lists'].update(captures['docs'])
    additions['comments'].update(captures['comments'])
    additions['rich'].update(captures['rich'])
    data['ads'].update(captures['ads'])
    puzzles = json.loads((Path(__file__).resolve().parents[1] / 'static/wave2_a/puzzles.json').read_text('utf-8'))
    data['subs'].update(puzzles['subs'])
    data['posts'].extend(puzzles['posts'])
    data['ads'].update(puzzles['ads'])
    additions['lists'].update(puzzles['docs'])
    additions['comments'].update(puzzles['comments'])
    announcements = json.loads((Path(__file__).resolve().parents[1] / 'static/wave2_a/announcements.json').read_text('utf-8'))
    for identifier, article in announcements.items():
        additions['rich'][identifier] = article['markup']
        if article['ad']:
            data['ads'][identifier] = article['ad']
    for post in data['posts']:
        if post['id'] in captures['metadata']:
            post.update(captures['metadata'][post['id']],kind='text')
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS r_documents (key TEXT PRIMARY KEY, content TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS r_muted_communities (
            owner TEXT NOT NULL, community TEXT NOT NULL COLLATE NOCASE,
            PRIMARY KEY(owner,community));
        CREATE TABLE IF NOT EXISTS r_formats (id TEXT PRIMARY KEY, markup TEXT, avatar TEXT);
        CREATE TABLE IF NOT EXISTS r_uploads (id TEXT PRIMARY KEY, mime TEXT, data BLOB);
        CREATE TABLE IF NOT EXISTS r_drafts (owner TEXT, community TEXT, data TEXT, PRIMARY KEY(owner,community));
        CREATE TABLE IF NOT EXISTS r_applications (owner TEXT, community TEXT, answers TEXT NOT NULL,
            PRIMARY KEY(owner,community));
        CREATE TABLE IF NOT EXISTS r_comment_owners (comment_id TEXT PRIMARY KEY, owner TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS r_comment_state (owner TEXT NOT NULL, comment_id TEXT NOT NULL,
            saved INTEGER DEFAULT 0, awarded INTEGER DEFAULT 0, vote INTEGER DEFAULT 0,
            PRIMARY KEY(owner,comment_id));
        CREATE INDEX IF NOT EXISTS r_comment_votes ON r_comment_state(comment_id);
        CREATE TABLE IF NOT EXISTS r_subs (
            name TEXT COLLATE NOCASE PRIMARY KEY, metadata TEXT NOT NULL,
            application TEXT DEFAULT '', muted INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS r_cards (
            post_id TEXT PRIMARY KEY, position INTEGER, flair TEXT, color TEXT, avatar TEXT,
            kind TEXT, image TEXT, gallery TEXT, content TEXT);
        CREATE TABLE IF NOT EXISTS comments (
            id TEXT PRIMARY KEY, post_id TEXT NOT NULL, parent_id TEXT NOT NULL,
            author TEXT NOT NULL, body TEXT NOT NULL, score INTEGER DEFAULT 0,
            age TEXT DEFAULT '刚刚', created TEXT DEFAULT '', avatar TEXT DEFAULT '',
            vote INTEGER DEFAULT 0, saved INTEGER DEFAULT 0, awarded INTEGER DEFAULT 0,
            removed INTEGER DEFAULT 0);
        CREATE VIEW IF NOT EXISTS r_comments AS SELECT rowid, * FROM comments;
        CREATE INDEX IF NOT EXISTS r_thread ON comments(post_id,parent_id);
        CREATE TABLE IF NOT EXISTS r_ads (route TEXT PRIMARY KEY, author TEXT, title TEXT, image TEXT, avatar TEXT);
    ''')
    for group in ('wiki', 'art', 'lists'):
        conn.executemany('INSERT OR IGNORE INTO r_documents VALUES (?,?)',
                         [(key,json.dumps(value)) for key,value in additions[group].items()])
    for name, community in data['subs'].items():
        conn.execute('INSERT OR IGNORE INTO communities(name,icon) VALUES (?,?)', (name, community['icon']))
        conn.execute('INSERT OR IGNORE INTO r_subs(name,metadata) VALUES (?,?)', (name, json.dumps(community)))
    for post in data['posts'] + additions['extra']:
        post['community'] = post['url'].split('/')[2]
        if post['id'] in discussion['previews']:
            color = {'Build Upgrade':'#FFD635','Build Help':'#FFAA50'}.get(post['flair'],post['color'])
            body = discussion['previews'][post['id']]
            if post['id']=='1ydbbpl':
                body = body.replace('Siege.\n\nMy previous setup:', 'Siege. My previous setup:')
            conn.execute('INSERT OR IGNORE INTO r_documents VALUES (?,?)',
                         ('preview/'+post['id'],json.dumps(dict(body=body,color=color))))
        if post['id'] == '1yiaoi4':
            post.update(flair='🛸 Project', color='#0079d3')
        if post['id'] == '1ygs31b':
            post['avatar'] = additions['art']['pin']
        conn.execute('''INSERT OR IGNORE INTO posts(id,community,author,title,body,url,score,comment_count,age,created,image)
            VALUES (:id,:community,:author,:title,:body,:url,:score,:comment_count,:age,:created,:image)''', post)
        conn.execute('''INSERT OR IGNORE INTO r_cards VALUES
            (:id,:position,:flair,:color,:avatar,:kind,:image,:gallery,:body)''',
            dict(post, gallery=json.dumps(post['gallery'])))
    conn.executemany('''INSERT OR IGNORE INTO comments(id,post_id,parent_id,author,body,score,age,created,avatar)
        VALUES (?,?,?,?,?,?,?,?,?)''', data['comments'])
    for identifier, markup in additions['rich'].items():
        conn.execute('INSERT OR IGNORE INTO r_formats VALUES (?,?,?)', (identifier, markup.replace('</br>', ''), ''))
    for identifier, values in additions['comments'].items():
        post, parent, author, body, score, created, avatar, markup = values
        age = conn.execute('SELECT age FROM posts WHERE id=?', (post,)).fetchone()
        if not age:
            continue
        conn.execute('''INSERT OR IGNORE INTO comments(id,post_id,parent_id,author,body,score,age,created,avatar)
            VALUES (?,?,?,?,?,?,?,?,?)''', (identifier,post,parent,author,body,score,age[0],created,avatar))
        conn.execute('INSERT OR IGNORE INTO r_formats VALUES (?,?,?)', (identifier,markup.replace('</br>', ''),avatar))
    data['ads']['r_localllama'] = data['ads']['1yi76jc']
    conn.executemany('INSERT OR IGNORE INTO r_ads VALUES (?,?,?,?,?)',
                     [(key, *ad) for key, ad in data['ads'].items() if ad[1]])
