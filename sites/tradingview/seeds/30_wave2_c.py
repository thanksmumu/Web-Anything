import json
import re
from pathlib import Path


def _restore_archive_text(value):
    if not value:
        return value

    def decode(match):
        try:
            return match.group().encode('latin-1').decode('utf-8')
        except UnicodeDecodeError:
            return match.group()

    value = value.replace('\xe2\xac \xef\xb8\x8e', '\u2b05\ufe0e')
    return re.sub(r'[\xc2-\xdf][\x80-\xbf]|[\xe0-\xef][\x80-\xbf]{2}|[\xf0-\xf4][\x80-\xbf]{3}',
                  decode, value)


def apply_seed(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS wc_wall_photos(
        position INTEGER PRIMARY KEY, image TEXT UNIQUE NOT NULL, credit TEXT NOT NULL)''')
    wall = Path(__file__).parents[1] / 'static/wave2_c/wall'
    photos = json.loads((wall / 'photos.json').read_text())
    conn.executemany('INSERT OR IGNORE INTO wc_wall_photos VALUES(?,?,?)',
                     [(position, '/static/wave2_c/wall/' + photo['file'], photo['credit'])
                      for position, photo in enumerate(photos) if (wall / photo['file']).is_file()])
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='wa_script_archive'").fetchone():
        for table in ('wa_script_archive', 'wb_posts'):
            rows = conn.execute(f'''SELECT rowid, title, description FROM {table} WHERE id IN
                (SELECT id FROM wa_script_archive WHERE feed='scripts_editors-picks' AND page=6)''').fetchall()
            for rowid, title, description in rows:
                restored = (_restore_archive_text(title), _restore_archive_text(description))
                if restored != (title, description):
                    conn.execute(f'UPDATE {table} SET title=?, description=? WHERE rowid=?', (*restored, rowid))
    data = json.loads((Path(__file__).parents[1] / 'static/wave2_c/catalog.json').read_text())
    additions = json.loads((Path(__file__).parents[1] / 'static/wave2_c/publications.json').read_text())
    sections = json.loads((Path(__file__).parents[1] / 'static/wave2_c/sections.json').read_text())
    additions['products'].update(sections)
    community = json.loads((Path(__file__).parents[1] / 'static/wave2_c/community.json').read_text())
    extensions = json.loads((Path(__file__).parents[1] / 'static/wave2_c/extensions.json').read_text())
    subpages = json.loads((Path(__file__).parents[1] / 'static/wave2_c/subpages.json').read_text())
    press = json.loads((Path(__file__).parents[1] / 'static/wave2_c/article_details.json').read_text())
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS wc_article_details(
            route TEXT PRIMARY KEY, provider TEXT NOT NULL, title TEXT NOT NULL, content TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS wc_script_positions(
            feed TEXT, page INTEGER, position INTEGER, post TEXT,
            PRIMARY KEY(feed,page,position));
        CREATE TABLE IF NOT EXISTS wc_surface_data(
            name TEXT PRIMARY KEY, content TEXT NOT NULL);
    ''')
    conn.executemany('INSERT OR IGNORE INTO wc_article_details VALUES(?,?,?,?)',
                     [(route, item['provider'], item['title'], json.dumps(item))
                      for route, item in press['articles'].items()])
    conn.executemany('INSERT OR IGNORE INTO wc_surface_data VALUES(?,?)',
                     [('section:' + name, json.dumps(item)) for name,item in subpages.items()])
    stock = subpages['mrna']
    metadata = dict(country='USA',category='Stocks',exchange='NASDAQ',news=[],headlines=[],
                    name='Moderna, Inc.',changes=stock['changes'],peers=[],technical=[],holdings=[],
                    tabs=['Overview','Financials','Filings','News','Community','Technicals','Forecasts','Seasonals','Options','ETFs','Bonds'])
    conn.execute('INSERT OR IGNORE INTO wb_symbols(code,slug,name,logo,meta,bars) VALUES (?,?,?,?,?,?)',
                 ('MRNA','NASDAQ-MRNA',metadata['name'],stock['logo'],json.dumps(metadata),'[]'))
    schwab = press['schw']
    schwab_meta = dict(metadata, name=schwab['name'], exchange='NYSE', changes=schwab['changes'],
                       sector='Finance', industry='Investment Banks/Brokers')
    conn.execute('INSERT OR IGNORE INTO wb_symbols(code,slug,name,logo,meta,bars) VALUES (?,?,?,?,?,?)',
                 ('SCHW','NYSE-SCHW',schwab['name'],schwab['logo'],json.dumps(schwab_meta),'[]'))
    oil = subpages['oil']
    conn.execute('''INSERT OR IGNORE INTO wb_posts(id,family,href,title,description,author,stamp,symbol,label,
                    photo,logo,kind,boosts,comments,views,cover) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                 ('vURSwYaT','ideas',oil['href'],oil['title'],oil['description'],'Pepperstone','Dec 14',
                  'SPOTCRUDE','WTI Cash (or Spot) Contract',oil.get('photo',''),oil.get('logo',''),'','4',0,'85',''))
    for section in ('stories','symbols'):
        conn.executemany('INSERT OR IGNORE INTO wc_surface_data VALUES(?,?)',
                         [(name,json.dumps(item)) for name,item in extensions[section].items()])
    for feed, pages in extensions['feeds'].items():
        for number, rows in enumerate(pages, 2):
            for position, row in enumerate(rows):
                key, title, description, author, stamp, photo, kind, boosts, comments, href = row
                conn.execute('''INSERT OR IGNORE INTO wb_posts
                    (id,family,href,title,description,author,stamp,symbol,label,photo,logo,kind,boosts,comments,video,views,cover,picked,source_href)
                    VALUES(?,'scripts',?,?,?,?,?,'','',?,'',?,?,?,0,'','',?,?)''',
                    (key,'/scripts/view/'+href.strip('/').split('/')[-1]+'/',title,description,author,stamp,
                     photo,kind,boosts,comments,int(feed=='scripts_editors-picks'),href))
                conn.execute('INSERT OR IGNORE INTO wc_script_positions VALUES(?,?,?,?)',
                             (feed,number,position,key))
    additions['products']['contest-directory'] = community['contests']
    additions['products']['chart-discussions'] = community['discussions']
    for key, story in community['stories'].items():
        additions['products']['publication-' + key] = story
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS wc_reply_boosts(
            publication TEXT, position INTEGER, PRIMARY KEY(publication,position));
        CREATE TABLE IF NOT EXISTS wc_pages(
            slug TEXT PRIMARY KEY, path TEXT UNIQUE, title TEXT, meta TEXT,
            favorite INTEGER DEFAULT 0, boosted INTEGER DEFAULT 0, following INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS wc_quotes(
            market TEXT, ticker TEXT, label TEXT, link TEXT, logo TEXT, metrics TEXT,
            PRIMARY KEY(market,ticker));
        CREATE TABLE IF NOT EXISTS wc_sections(
            slug TEXT PRIMARY KEY, title TEXT, subtitle TEXT, featured INTEGER);
        CREATE TABLE IF NOT EXISTS wc_cards(
            section TEXT, position INTEGER, label TEXT, link TEXT, logo TEXT, details TEXT,
            PRIMARY KEY(section,position));
        CREATE TABLE IF NOT EXISTS wc_reviews(
            broker TEXT, author TEXT, body TEXT, stamp TEXT, stars TEXT, reply TEXT,
            PRIMARY KEY(broker,author,body));
        CREATE TABLE IF NOT EXISTS wc_comments(
            id INTEGER PRIMARY KEY, slug TEXT, author TEXT, stamp TEXT, body TEXT,
            boosted INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS wc_screens(owner TEXT NOT NULL, name TEXT NOT NULL, filters TEXT NOT NULL, PRIMARY KEY(owner,name));
        CREATE TABLE IF NOT EXISTS wc_products(name TEXT PRIMARY KEY, content TEXT NOT NULL);
    ''')
    conn.executemany('INSERT OR IGNORE INTO wc_products VALUES(?,?)',
                     [(name,json.dumps(content)) for name,content in additions['products'].items()])
    for slug,path,title,meta in data['pages']:
        if path.startswith('/script/'):
            meta['code'] = additions['sources'][slug[:8]]
            conn.execute("UPDATE wc_pages SET meta=json_set(meta,'$.code',?) WHERE slug=? AND json_extract(meta,'$.code') IS NOT ?",
                         (meta['code'],slug,meta['code']))
    for section,groups in sections.items():
        for heading,links in groups.items():
            for index,(href,label) in enumerate(links):
                if href.startswith('/symbols/'):
                    conn.execute('INSERT OR IGNORE INTO wc_cards VALUES(?,?,?,?,?,?)',
                                 (section+':'+heading,index,label,href,'',''))
    for index,(code,label) in enumerate([('BTC.D','Bitcoin dominance'),('BTC','Bitcoin market cap'),('TOTAL_TVL','Total value locked')]):
        conn.execute('INSERT OR IGNORE INTO wc_cards VALUES(?,?,?,?,?,?)',
                     ('crypto-dominance',index,label,'/symbols/'+code+'/','',code))
    for slug,path,title,description,heads,rows in additions['lists']:
        group = path.split('/')[2]
        meta = next(dict(row[3]) for row in data['pages'] if row[1].startswith('/markets/'+group+'/') and 'heads' in row[3])
        meta.update(description=description,heads=heads)
        meta['crumbs'] = [*meta['crumbs'][:2],meta['pills'][0 if group=='indices' else 1]]
        data['pages'].append([slug,path,title,meta])
        data['quotes'].extend([[slug,*row] for row in rows])
    conn.executemany('INSERT OR IGNORE INTO wc_pages(slug,path,title,meta) VALUES(?,?,?,?)',
                     [(slug,path,title,json.dumps(meta)) for slug,path,title,meta in data['pages']])
    conn.executemany('INSERT OR IGNORE INTO wc_quotes VALUES(?,?,?,?,?,?)',
                     [(*values,json.dumps(metrics)) for *values,metrics in data['quotes']])
    for slug,title,subtitle,featured,cards in data['sections']:
        conn.execute('INSERT OR IGNORE INTO wc_sections VALUES(?,?,?,?)', (slug,title,subtitle,featured))
        conn.executemany('INSERT OR IGNORE INTO wc_cards VALUES(?,?,?,?,?,?)',
                         [(slug,index,row['name'],row['href'],row['logo'],row['extra']) for index,row in enumerate(cards)])
    conn.executemany('INSERT OR IGNORE INTO wc_reviews VALUES(?,?,?,?,?,?)', data['reviews'])
    conn.executemany('INSERT OR IGNORE INTO wc_comments(id,slug,author,stamp,body) VALUES(?,?,?,?,?)',
                     [(index,*row) for index,row in enumerate(data['comments'],1)])
