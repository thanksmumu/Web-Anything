import json
from pathlib import Path


def apply_seed(conn):
    record = json.loads(Path(__file__).with_name('okx_sections.json').read_text(encoding='utf8'))
    profile = json.loads(conn.execute("SELECT payload FROM wb_public_data WHERE name='broker_okx'").fetchone()[0])
    meta = dict(logo=profile['logo'], kind='Exchange', rating='4.4', best='Best 2025',
                stats=[['Ratings', '22.6 K'], ['Traders', '283.2 K'], ['Publications', '11'], ['Followers', '49.2 K']])
    conn.execute("INSERT INTO wc_pages(slug,path,title,meta) VALUES('OKX','/broker/OKX','OKX',?)", (json.dumps(meta),))
    for position, post in enumerate(record.pop('posts')):
        conn.execute('''INSERT OR IGNORE INTO wb_posts(id,family,href,title,description,author,stamp,symbol,label,photo,logo,kind,views,cover)
                        VALUES(:id,'ideas',:href,:title,:description,'OKX',:stamp,:symbol,:symbol,'','','','','')''', post)
        conn.execute("INSERT OR IGNORE INTO wb_feed VALUES('broker:OKX',?,?)", (post['id'], position))
    record['reviews'] = [dict(body=body, author='', stamp='', stars='') for body in profile['reviews']]
    conn.execute("INSERT OR REPLACE INTO wb_regions VALUES('OKX',?)", (json.dumps(record),))
