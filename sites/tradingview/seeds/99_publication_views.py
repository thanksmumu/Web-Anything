import json
from pathlib import Path


def apply_seed(conn):
    views = json.loads(Path(__file__).with_name('publication_views.json').read_text())
    conn.execute("UPDATE wb_feed SET position=position+? WHERE feed='ideas'", (len(views['ideas']),))
    for position, post in enumerate(views['ideas']):
        conn.execute("INSERT OR REPLACE INTO wb_feed(feed,post,position) SELECT 'ideas',id,? FROM wb_posts WHERE id=?", (position,post))
    conn.execute('CREATE TABLE publication_readouts(post TEXT PRIMARY KEY, data TEXT NOT NULL)')
    conn.executemany('INSERT INTO publication_readouts VALUES(?,?)', [(key,json.dumps(values)) for key,values in views['legends'].items()])
    for position, age in enumerate(views['flow_ages']):
        conn.execute("UPDATE wa_stories SET age=? WHERE coalesce(age,'')='' AND href IN (SELECT href FROM flow_order WHERE position=?)",(age,position))
