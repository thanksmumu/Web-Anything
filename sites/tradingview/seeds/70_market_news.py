import json
from pathlib import Path


def apply_seed(conn):
    sections = json.loads((Path(__file__).resolve().parents[1] / 'static/wave2_c/sections.json').read_text())
    for groups in sections.values():
        for href, label in groups.get('Top stories', []):
            if not href.startswith('/news/'):
                continue
            stamp, provider, headline = label.partition('TradingView')
            if not provider:
                headline, stamp = label, ''
            conn.execute('''INSERT INTO home_items(section,category,href,title,stamp,author,description,image,boosts)
                SELECT 'market-news','News',?,?,?,?,?,?,0 WHERE NOT EXISTS
                (SELECT 1 FROM home_items WHERE href=?) AND NOT EXISTS
                (SELECT 1 FROM wa_stories WHERE href=?)''',
                (href, headline, stamp, provider, '', '', href, href))
