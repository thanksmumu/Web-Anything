import json
import random
from pathlib import Path


def apply_seed(conn):
    region_dir = Path(__file__).parents[1] / 'static/wave2_b'
    regions = json.loads((Path(__file__).parents[1] / 'static/wave2_b/regions.json').read_text())
    regions.update(json.loads((region_dir / 'regional.json').read_text()))
    quotes = json.loads((region_dir / 'china-stocks.json').read_text())
    conn.execute('CREATE TABLE IF NOT EXISTS wb_china_quotes(code TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    conn.executemany('INSERT OR IGNORE INTO wb_china_quotes VALUES(?,?)',
                     ((quote['code'], json.dumps(quote, ensure_ascii=False)) for quote in quotes))
    conn.execute('CREATE TABLE IF NOT EXISTS wb_regions(slug TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    conn.executemany('INSERT OR IGNORE INTO wb_regions VALUES(?,?)',
                     ((slug, json.dumps(record, ensure_ascii=False)) for slug, record in regions.items()))
    markets = json.loads((Path(__file__).parents[1] / 'static/wave2_b/markets.json').read_text())
    conn.execute('CREATE TABLE IF NOT EXISTS wb_market_data(name TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    conn.executemany('INSERT OR IGNORE INTO wb_market_data VALUES(?,?)',
                     ((name, json.dumps(value, ensure_ascii=False)) for name, value in markets.items()))
    details = json.loads((Path(__file__).parents[1] / 'static/wave2_b/details.json').read_text())
    conn.execute('CREATE TABLE IF NOT EXISTS wb_contests(id INTEGER PRIMARY KEY, title TEXT, meta TEXT, description TEXT, dates TEXT)')
    conn.executemany('INSERT OR IGNORE INTO wb_contests VALUES(?,?,?,?,?)', details['contests'])
    data = json.loads((Path(__file__).parents[1] / 'static/wave2_b/catalog.json').read_text())
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS wb_posts(
            id TEXT PRIMARY KEY, family TEXT, href TEXT UNIQUE, title TEXT, description TEXT,
            author TEXT, stamp TEXT, symbol TEXT, label TEXT, photo TEXT, logo TEXT, kind TEXT,
            boosts INTEGER DEFAULT 0, comments INTEGER DEFAULT 0, video INTEGER DEFAULT 0,
            views TEXT, cover TEXT, picked INTEGER DEFAULT 0, source_href TEXT,
            boosted INTEGER DEFAULT 0, saved INTEGER DEFAULT 0, following INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS wb_feed(feed TEXT, post TEXT, position INTEGER, PRIMARY KEY(feed,post));
        CREATE TABLE IF NOT EXISTS wb_comments(id TEXT PRIMARY KEY, post TEXT, author TEXT, body TEXT);
        CREATE TABLE IF NOT EXISTS wb_symbols(code TEXT PRIMARY KEY, slug TEXT, name TEXT,
            logo TEXT, meta TEXT, bars TEXT, watched INTEGER DEFAULT 0, settings TEXT DEFAULT '{}');
        CREATE TABLE IF NOT EXISTS wb_objects(id INTEGER PRIMARY KEY, code TEXT, kind TEXT, value TEXT);
        CREATE TABLE IF NOT EXISTS wb_curves(id INTEGER PRIMARY KEY, country TEXT, label TEXT, rates TEXT);
    ''')
    conn.executemany('''INSERT OR IGNORE INTO wb_posts VALUES(:id,:family,:href,:title,:description,
        :author,:stamp,:symbol,:label,:photo,:logo,:kind,:boosts,:comments,:video,:views,:cover,
        :picked,:source_href,0,0,0)''', data['posts'])
    conn.executemany('INSERT OR IGNORE INTO wb_feed VALUES(?,?,?)', data['feeds'])
    catalog = json.loads((Path(__file__).parents[1] / 'static/wave2_b/b2/fixtures.json').read_text())
    catalog['china']['name'] = 'Mainland China'
    metrics = json.loads((region_dir / 'publication-metrics.json').read_text())
    for post in catalog['PepperstonePosts']:
        if post['id'] in metrics:
            post['comments'], post['boosts'], post['instrument'] = metrics[post['id']]
    conn.execute('CREATE TABLE IF NOT EXISTS wb_public_data(name TEXT PRIMARY KEY,payload TEXT NOT NULL)')
    conn.executemany('INSERT OR IGNORE INTO wb_public_data VALUES(?,?)',
                     ((name,json.dumps(item,ensure_ascii=False)) for name,item in catalog.items()))
    for broker in ('EdgeClear','CoinJar','Pepperstone'):
        for position, post in enumerate(catalog[broker+'Posts']):
            conn.execute('''INSERT OR IGNORE INTO wb_posts(id,family,href,title,description,author,stamp,
                         symbol,label,photo,logo,kind,boosts,comments,source_href)
                         VALUES(:id,'ideas',:href,:title,:description,:author,:stamp,:symbol,:symbol,
                         :photo,:logo,'',:boosts,:comments,:href)''',post)
            conn.execute('INSERT OR IGNORE INTO wb_feed VALUES(?,?,?)',('broker:'+broker,post['id'],position))
    conn.execute('''INSERT OR IGNORE INTO wb_posts(id,family,href,title,description,author,symbol,label,kind,picked,comments)
                    VALUES('OnpsZufw','ideas','/chart/SPX/OnpsZufw-Were-You-a-Good-Trader-in-2026-or-Just-a-Lucky-One/',
                    'Were You a Good Trader in 2026 or Just a Lucky One?',?,'TradingView','SPX','S&P 500 Index','Education',1,16)''', (details['article'],))
    conn.executemany('INSERT OR IGNORE INTO wb_comments VALUES(?,?,?,?)', data['comments'])
    for index, (country, label, rates) in enumerate(data['curves'], 1):
        conn.execute('INSERT OR IGNORE INTO wb_curves VALUES(?,?,?,?)', (index, country, label, json.dumps(rates)))
    prices = {'AAPL': 249.18, 'MSFT': 485.62, 'SPX': 6730.41, 'NDX': 24452.52,
              'NI225': 48312.1, '000001': 3924.58, 'UKX': 9753.92, 'BTCUSD': 47420.91,
              'ETHUSD': 1078.23, 'NVDA': 177.35, 'XAUUSD': 3677.85, 'DXY': 106.288}
    for post in data['posts']:
        code = post['symbol']
        if code:
            data['symbols'].setdefault(code, dict(slug=code, name=post['label'], logo=post['logo'],
                category='Markets', country='', exchange='', news=[], changes=[],
                tabs=['Overview', 'News', 'Community', 'Technicals', 'Seasonals']))
    for code, item in data['symbols'].items():
        rng = random.Random(code)
        price = prices.get(code, rng.uniform(50, 500))
        bars = []
        for _ in range(260):
            opening = price * rng.uniform(.985, 1.014)
            bars.append([round(number, 4) for number in (opening, max(price, opening)*rng.uniform(1,1.006),
                         min(price, opening)*rng.uniform(.994,1), price, rng.randint(15000, 2900000))])
            price = opening
        conn.execute('INSERT OR IGNORE INTO wb_symbols(code,slug,name,logo,meta,bars) VALUES(?,?,?,?,?,?)',
                     (code, item['slug'], item['name'], item['logo'], json.dumps(item), json.dumps(bars[::-1])))
