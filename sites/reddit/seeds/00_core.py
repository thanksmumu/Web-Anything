import json
from pathlib import Path


def apply_seed(conn):
    conn.executescript('''
        CREATE TABLE posts (
            id TEXT PRIMARY KEY, community TEXT NOT NULL, author TEXT NOT NULL,
            title TEXT NOT NULL, body TEXT DEFAULT '', url TEXT NOT NULL,
            score INTEGER DEFAULT 0, comment_count INTEGER DEFAULT 0,
            reposts INTEGER DEFAULT 0, age TEXT DEFAULT '刚刚', created TEXT DEFAULT '',
            image TEXT DEFAULT '', promoted INTEGER DEFAULT 0, feed_rank INTEGER DEFAULT 0,
            vote INTEGER DEFAULT 0, saved INTEGER DEFAULT 0, hidden INTEGER DEFAULT 0,
            followed INTEGER DEFAULT 0, reported TEXT DEFAULT '', awarded INTEGER DEFAULT 0
        );
        CREATE TABLE communities (name TEXT PRIMARY KEY COLLATE NOCASE, icon TEXT, joined INTEGER DEFAULT 0);
        CREATE TABLE recent_posts (owner TEXT NOT NULL, post_id TEXT NOT NULL, position INTEGER NOT NULL,
            PRIMARY KEY(owner,post_id));
        CREATE INDEX recent_order ON recent_posts(owner,position DESC);
        CREATE TABLE preferences (name TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE viewer_preferences (owner TEXT NOT NULL, name TEXT NOT NULL,
            value TEXT NOT NULL, PRIMARY KEY(owner,name));
        CREATE TABLE notifications (id INTEGER PRIMARY KEY, title TEXT, body TEXT, url TEXT,
            read INTEGER DEFAULT 0, age TEXT DEFAULT '刚刚', community TEXT);
        CREATE TABLE custom_feeds (id INTEGER PRIMARY KEY, owner TEXT NOT NULL,
            name TEXT NOT NULL, communities TEXT NOT NULL, UNIQUE(owner,name));
    ''')
    rows = json.loads(Path(__file__).with_name('public_posts.json').read_text(encoding='utf-8'))
    conn.executemany('''INSERT INTO posts (id,community,author,title,body,url,score,comment_count,
        reposts,age,created,image,promoted,feed_rank) VALUES (:id,:community,:author,:title,:body,
        :url,:score,:comment_count,:reposts,:age,:created,:image,:promoted,:feed_rank)''', rows)
    conn.executemany('INSERT INTO communities(name,icon) VALUES (?,?)', [
        ('Business_in_China', '/static/captured/5dd6f7f1b6e2b4b8de13d0d2.webp'),
        ('GenerationX', '/static/captured/39f399e7250b18956af507c6.webp'),
        ('LocalLLaMA', '/static/captured/87899a9e77452d83ed1fe6c4.webp'),
        ('buildapc', '/static/captured/102555c584a3678f2c0167ef.webp')])
    conn.executemany("INSERT INTO recent_posts VALUES ('',?,?)", [('1yhlv9w', 2), ('1yn03mn', 1)])
    conn.executemany('INSERT INTO preferences VALUES (?,?)', [
        ('sidebar', 'initial'), ('view', 'card'), ('theme', 'light')])
