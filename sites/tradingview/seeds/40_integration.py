import json
import random
from urllib.parse import urlsplit


def apply_seed(conn):
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS saved_screens(market TEXT, name TEXT, config TEXT, PRIMARY KEY(market,name));
        CREATE TABLE IF NOT EXISTS economic_events(id INTEGER PRIMARY KEY,time TEXT,country TEXT,event TEXT,forecast TEXT,prior TEXT);
        CREATE TABLE IF NOT EXISTS news_saved(href TEXT PRIMARY KEY);
    ''')
    events = [
        ('21:00','Russia','Foreign Exchange Reserves','','689.1 B $'),
        ('21:15','European Union','Deposit Facility Rate','2.75%',''),
        ('21:15','European Union','ECB Interest Rate Decision','2.9%',''),
        ('21:15','European Union','Marginal Lending Rate','','2.9%'),
        ('21:30','USA','Building Permits MoM Prel','','−7.4%'),
        ('21:30','USA','Building Permits Prel','1.31 M','1.295 M'),
        ('21:30','Canada','Commodity Prices YoY','','23.5%'),
        ('21:30','USA','Continuing Jobless Claims','1,690 K','1,661 K'),
        ('21:30','USA','Export Prices MoM','−0.8%','1.1%'),
        ('21:30','USA','Export Prices YoY','','11.76%'),
        ('21:30','Canada','Foreign Securities Purchases','','19.46 B C$'),
        ('21:30','Canada','House Price Index YoY','','−1.88%'),
        ('21:30','USA','Housing Starts','1.254 M','1.309 M'),
        ('21:30','USA','Housing Starts MoM','','9.9%'),
        ('21:30','USA','Import Prices MoM','−0.4%','1.1%'),
        ('21:30','USA','Initial Jobless Claims','195 K','193 K')]
    conn.executemany('INSERT OR IGNORE INTO economic_events VALUES(?,?,?,?,?,?)',[(idx,*event) for idx,event in enumerate(events,1)])
    groups={'stocks-usa':'Stocks','world-stocks':'Stocks','cryptocurrencies':'Crypto','currencies':'Forex','indices':'Indices','etfs':'Funds','futures':'Futures','world-economy':'Economy','prices-all':'Crypto','quotes-major':'Indices','quotes-all':'Futures'}
    rows=conn.execute('SELECT section,label,link,logo FROM wc_cards UNION ALL SELECT market,label,link,logo FROM wc_quotes').fetchall()
    for section,label,link,logo in rows:
        if not link.startswith('/symbols/'): continue
        slug=urlsplit(link).path.strip('/').split('/')[1].upper()
        code=slug.split('-')[-1]
        category=groups.get(section,'Bonds')
        meta=dict(country='',category=category,exchange=slug.split('-')[0] if '-' in slug else '',news=[],changes=[],tabs=['Overview','News','Community','Technicals','Financials'])
        if not conn.execute('SELECT 1 FROM wb_symbols WHERE code=?',(code,)).fetchone():
            generator=random.Random(code)
            price=generator.uniform(10,400)
            bars=[]
            for index in range(260):
                close=round(price*generator.uniform(.98,1.02),4)
                bars.append([round(price,4),round(max(price,close)*1.005,4),round(min(price,close)*.995,4),close,generator.randint(15000,2900000)])
                price=close
            conn.execute('INSERT INTO wb_symbols(code,slug,name,logo,meta,bars) VALUES(?,?,?,?,?,?)',(code,slug,label,logo,json.dumps(meta),json.dumps(bars)))
        if not conn.execute("SELECT 1 FROM home_items WHERE section='symbols' AND title=?",(code,)).fetchone():
            conn.execute("INSERT INTO home_items(section,title,href,description,image,category,author,profile) VALUES('symbols',?,?,?,?,?,'','')",(code,link,label,logo,category))
    for title,href,description,author,stamp,image,boosts,comments in conn.execute("SELECT title,href,description,author,stamp,image,boosts,comments FROM home_items WHERE href LIKE '/chart/%/%' OR href LIKE '/script/%'").fetchall():
        parts=href.strip('/').split('/')
        key=parts[-1][:8]
        family='ideas' if parts[0]=='chart' else 'scripts'
        conn.execute('''INSERT OR IGNORE INTO wb_posts(id,family,href,title,description,author,stamp,symbol,label,photo,logo,kind,boosts,comments,views,cover,source_href)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(key,family,href,title,description,author.removeprefix('by '),stamp,parts[1] if family=='ideas' else '',title,image,'','Trading idea' if family=='ideas' else 'Indicator',boosts or 0,comments or 0,'',image,href))
