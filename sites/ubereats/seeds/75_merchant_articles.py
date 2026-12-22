import json
from pathlib import Path


def apply_seed(conn):
    articles = json.loads(Path(__file__).with_name('merchant_articles.json').read_text(encoding='utf-8'))
    for article in articles:
        conn.execute('INSERT INTO merchant_pages(path,title,intro,hero,images,blocks) VALUES (?,?,?,?,?,?)',
                     (article['path'], article['title'], article['date'], article['photo'], '[]',
                      json.dumps(article['content'], ensure_ascii=False)))
