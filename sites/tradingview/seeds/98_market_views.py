import json
import random
from pathlib import Path


def apply_seed(conn):
    conn.execute('CREATE TABLE screen_financials(code TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    for code, bars in conn.execute('SELECT code,bars FROM wb_symbols'):
        history = json.loads(bars)
        if not history:
            continue
        rng = random.Random('financial-statements:' + code)
        price = history[-1][3]
        shares = rng.randint(25, 12000) * 1000000
        cap = price * shares
        revenue = cap * rng.uniform(.08, 1.6)
        income = revenue * rng.uniform(-.06, .35)
        cash = revenue * rng.uniform(.06, .55)
        equity = cap * rng.uniform(.05, .9)
        average = sum(row[4] for row in history[-20:]) / min(20,len(history))
        metrics = dict(cap=cap, revenue=revenue, cash=cash, income=income, pe=cap/income if income>0 else None,
                       eps=income/shares, growth=rng.uniform(-25,65), dividend=rng.uniform(0,6),
                       margin=100*income/max(revenue,1), efficiency=100*income/max(equity,1), equity=equity,
                       relative=history[-1][4]/max(average,1), target=price*rng.uniform(.8,1.35),
                       flow=income*rng.uniform(.5,1.5), sma=sum(row[3] for row in history[-20:])/min(20,len(history)),
                       book=equity/shares, extended=price*rng.uniform(.98,1.02))
        metrics['value'] = price / max(metrics['target'],.01)
        conn.execute('INSERT OR REPLACE INTO screen_financials VALUES (?,?)',(code,json.dumps(metrics)))
    conn.execute('CREATE TABLE flow_order(href TEXT PRIMARY KEY, position INTEGER)')
    data = json.loads(Path(__file__).with_name('market_views.json').read_text())
    for position, item in enumerate(data['feed']):
        href,title,provider,age = item
        if not conn.execute('SELECT 1 FROM wa_stories WHERE href=?',(href,)).fetchone():
            conn.execute('INSERT INTO wa_stories(section,href,title,provider,age,logos) VALUES(?,?,?,?,?,?)',('Full feed',href,title,provider,age,''))
        conn.execute('INSERT OR IGNORE INTO flow_order VALUES(?,?)',(href,position))
    conn.execute('CREATE TABLE contest_archive(slug TEXT PRIMARY KEY, details TEXT)')
    for slug, detail in data['contests'].items():
        conn.execute('INSERT INTO contest_archive VALUES(?,?)',(slug,json.dumps(detail)))
    conn.execute('CREATE TABLE article_context(route TEXT PRIMARY KEY, tags TEXT)')
    for route, tags in data['tags'].items():
        conn.execute('INSERT INTO article_context VALUES (?,?)',(route,json.dumps(tags)))
    topics = json.loads(Path(__file__).with_name('wire_topics.json').read_text())
    for route, tags in topics.items():
        conn.execute('INSERT OR REPLACE INTO article_context VALUES (?,?)', (route,json.dumps(tags)))
