import json
from pathlib import Path


def apply_seed(conn):
    conn.executescript('''
        ALTER TABLE wb_comments RENAME TO comments;
        ALTER TABLE comments RENAME COLUMN post TO post_id;
        CREATE VIEW wb_comments AS SELECT id,post_id AS post,author,body FROM comments;
        CREATE INDEX comment_thread ON comments(post_id);
        CREATE TABLE publication_content(post_id TEXT PRIMARY KEY,blocks TEXT NOT NULL);
        CREATE TABLE market_sectors(sector TEXT PRIMARY KEY,change TEXT);
        CREATE TABLE economy_growth(country TEXT PRIMARY KEY,growth TEXT,gdp TEXT,flag TEXT);
        CREATE TABLE subscription_plans(name TEXT PRIMARY KEY,annual REAL,monthly REAL);
    ''')
    data=json.loads(Path(__file__).with_name('supplement.json').read_text())
    conn.execute('INSERT INTO publication_content VALUES(?,?)',('calendar',json.dumps(data.pop('calendar'))))
    conn.executemany('INSERT INTO market_sectors VALUES(?,?)',data.pop('sectors'))
    conn.executemany('INSERT INTO economy_growth VALUES(?,?,?,?)',data.pop('gdp'))
    conn.executemany('INSERT INTO subscription_plans VALUES(?,?,?)', [
        ('Essential',12.95,14.95),('Plus',29.95,34.95),('Premium',59.95,69.95),('Ultimate',199.95,239.95)])
    for key,entry in data.items():
        if 'article' in entry:
            conn.execute('INSERT INTO publication_content VALUES(?,?)',(key,json.dumps(entry['article'])))
        elif 'story' in entry:
            conn.execute('UPDATE home_items SET description=? WHERE href=?',('\n\n'.join(entry['story'][3:]),key))
        elif key in ('PEPPERSTONE','EDGECLEAR','COINJAR','ipo-calendar'):
            conn.execute('UPDATE wc_pages SET meta=json_patch(meta,?) WHERE slug=? COLLATE NOCASE',(json.dumps(entry),key))
        else:
            entry['headlines']=entry.pop('news')
            for idea in entry.pop('ideas',[]):
                conn.execute('''INSERT OR IGNORE INTO wb_posts
                    (id,family,href,title,description,author,stamp,symbol,label,photo,logo,kind,views,cover,source_href)
                    SELECT :id,'ideas',:href,:title,:description,:author,:stamp,code,name,:photo,logo,'Trading idea','','',:href
                    FROM wb_symbols WHERE code=:code''',dict(idea,code=key))
            conn.execute('UPDATE wb_symbols SET meta=json_patch(meta,?) WHERE code=?',(json.dumps(entry),key))
            for provider,title,href in entry['headlines']:
                conn.execute('''INSERT INTO home_items(section,category,author,title,href,description,image,profile,stamp)
                    SELECT 'index-news','News',?,?,?,'','','','' WHERE NOT EXISTS (SELECT 1 FROM home_items WHERE href=?)''',
                    (provider,title,href,href))
