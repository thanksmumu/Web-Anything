import json
from pathlib import Path


def apply_seed(conn):
    data = json.loads(Path(__file__).with_name('repair_public.json').read_text())
    post = data['post']
    conn.execute('''INSERT INTO posts(id,community,author,title,body,url,score,comment_count,reposts,age,created)
                  VALUES(:id,'mildlyinfuriating',:author,:title,:body,:url,:score,:comments,1,'23小时前',:created)''',post)
    conn.execute("INSERT INTO r_cards VALUES(?,0,'','','','text','','[]',?)",(post['id'],post['body']))
    conn.execute('CREATE TABLE popular_order(position INTEGER PRIMARY KEY,post_id TEXT UNIQUE,image TEXT)')
    conn.executemany('INSERT INTO popular_order VALUES(?,?,?)',[(1,post['id'],''),(2,'meta-spark',data['image']),(3,'35gir1b7ly7i1','')])
    conn.execute('INSERT INTO developer_content VALUES(?,?)',('sections',json.dumps(data['sections'])))
    blog = json.loads(conn.execute("SELECT body FROM developer_content WHERE name='blog'").fetchone()[0])
    for article,minutes in zip(blog,data['times']):
        article['read_time'] = minutes
    conn.execute("UPDATE developer_content SET body=? WHERE name='blog'",(json.dumps(blog),))
