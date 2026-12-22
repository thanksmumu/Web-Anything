import json
import random
from pathlib import Path


def add_instrument(conn, post):
    code = post['symbol']
    if conn.execute('SELECT 1 FROM wb_symbols WHERE code=?', (code,)).fetchone():
        return
    if len(post['quote']) != 4:
        return
    opening, high, low, close = [float(value.replace(',', '')) for value in post['quote']]
    if code == 'AMIX':
        name, exchange, category, volume = 'Autonomix Medical, Inc.', 'NASDAQ', 'Stocks', 3020000
    elif code == 'GBPJPY':
        name, exchange, category, volume = 'British Pound / Japanese Yen', 'FX', 'Forex', 0
    else:
        return
    slug = exchange + '-' + code
    meta = dict(country='USA' if code == 'AMIX' else '', category=category, exchange=exchange,
                news=[], changes=[], tabs=['Overview','Financials','Filings','News','Community','Technicals','Forecasts','Seasonals']
                if code == 'AMIX' else ['Overview','News','Community','Technicals'])
    rng = random.Random(code)
    bars = [[opening, high, low, close, volume]]
    for index in range(259):
        close = opening
        opening = round(close * rng.uniform(.98, 1.02), 4)
        bars.append([opening, round(max(opening,close)*1.005,4), round(min(opening,close)*.995,4),
                     close, rng.randint(15000,2900000) if volume else 0])
    conn.execute('INSERT INTO wb_symbols(code,slug,name,logo,meta,bars) VALUES(?,?,?,?,?,?)',
                 (code,slug,name,post['logo'],json.dumps(meta),json.dumps(bars[::-1])))
    conn.execute("""INSERT INTO home_items(section,title,href,description,image,category,author,profile)
                    VALUES('symbols',?,?,?,?,?,'','')""",(code,'/symbols/'+slug+'/',name,post['logo'],category))


def apply_seed(conn):
    blocks = Path(__file__).with_name('aperture_blocks.json').read_text(encoding='utf-8')
    conn.execute('INSERT OR REPLACE INTO publication_content(post_id,blocks) VALUES(?,?)',('3iB9D4Bl',blocks))
    data = json.loads(Path(__file__).with_name('public_repair.json').read_text(encoding='utf-8'))
    for author in data['profiles']:
        conn.execute('INSERT OR IGNORE INTO wa_authors VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                     (author['name'],author['avatar'],'','Last seen',*author['stats'],author['bio'],author['joined'],'','','',0))
        for item in author['posts']:
            conn.execute('''INSERT INTO wa_publications(author,kind,title,description,href,image,symbol,direction,stamp,comments,boosts,pick)
                         VALUES(:author,'Ideas',:title,:description,:href,:photo,:logo,'',:stamp,:comments,:boosts,'')''',
                         dict(item,author=author['name']))
    for post in data['posts']:
        if post['symbol'] == 'AMIX':
            post['logo'] = data['amix'] or post['logo']
        add_instrument(conn,post)
        post['picked'] = int(post['family']=='scripts')
        conn.execute('''INSERT INTO wb_posts(id,family,href,title,description,author,stamp,symbol,label,photo,logo,kind,boosts,comments,views,cover,picked,source_href)
            VALUES(:id,:family,:href,:title,:description,:author,:stamp,:symbol,:label,:photo,:logo,:kind,:boosts,:comments,:views,:photo,:picked,:href)
            ON CONFLICT(id) DO UPDATE SET title=excluded.title, description=coalesce(nullif(excluded.description,''),wb_posts.description),
            author=coalesce(nullif(excluded.author,''),wb_posts.author),picked=max(wb_posts.picked,excluded.picked),
            photo=coalesce(nullif(excluded.photo,''),wb_posts.photo),logo=coalesce(nullif(excluded.logo,''),wb_posts.logo)''',post)
    feed = 'scripts_editors_picks'
    conn.execute('UPDATE wb_feed SET position=position+? WHERE feed=?',(len(data['order']),feed))
    for rank, identifier in enumerate(data['order']):
        conn.execute('INSERT OR REPLACE INTO wb_feed(feed,post,position) SELECT ?,id,? FROM wb_posts WHERE id=?',(feed,rank,identifier))
    conn.execute("UPDATE wc_pages SET meta=json_patch(meta,?) WHERE slug='OKX'", (json.dumps(data['okx']),))
    for item in data['brokers']:
        conn.execute('''UPDATE wb_posts SET photo=coalesce(nullif(:photo,''),photo), logo=coalesce(nullif(:logo,''),logo),
                     stamp=coalesce(nullif(:stamp,''),stamp),boosts=max(boosts,:boosts),comments=max(comments,:comments)
                     WHERE id=:key''',dict(item,key=item['href'].strip('/').split('/')[-1][:8]))
    for region, payload in data['regions'].items():
        if region == 'canada' and not payload.get('flag') and (Path(__file__).parents[1]/'static/shared/flag-CA.svg').exists():
            payload['flag']='/static/shared/flag-CA.svg'
        if payload.get('flag'):
            conn.execute('UPDATE wb_regions SET payload=? WHERE slug=?',(json.dumps(payload),region))
    conn.execute('''INSERT INTO home_items(section,category,author,title,href,description,image,profile,stamp)
                    VALUES('news','News',:provider,:title,:href,:description,:logo,'','')''',data['wire'])
