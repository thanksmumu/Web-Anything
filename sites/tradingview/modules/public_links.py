import json
from contextlib import closing
from urllib.parse import urlencode

from flask import jsonify, redirect, render_template, request


def install(app, get_conn):
    @app.get('/widget-docs/')
    @app.get('/widget-docs/<path:document>/')
    def widget_document(document='widgets/charts/symbol-overview'):
        with closing(get_conn()) as conn:
            links = conn.execute('SELECT * FROM widget_links ORDER BY rowid').fetchall()
            assets = [dict(row) for row in conn.execute('''SELECT code, name, slug, bars FROM wb_symbols
                WHERE bars!='[]' ORDER BY CASE code WHEN 'AAPL' THEN 0 WHEN 'GOOGL' THEN 1 WHEN 'MSFT' THEN 2 ELSE 3 END,code''')]
            for asset in assets:
                asset['bars'] = [bar[3] for bar in json.loads(asset['bars'])[-90:]]
            path = '/widget-docs/' + document.strip('/')
            title = next((row['title'] for row in links if row['path']==path), document.split('/')[-1].replace('-', ' ').title())
            article = conn.execute('SELECT * FROM wa_landing_items WHERE rtrim(target,"/")=?',(path,)).fetchone()
            return render_template('widget_document.html', links=links, assets=assets, title=title, path=path, article=article)

    @app.get('/brokers/compare/<pair>/')
    def compare_pair(pair):
        with closing(get_conn()) as conn:
            names = {row['href'].strip('/').split('/')[-1].lower(): row['name'] for row in conn.execute('SELECT name,href FROM wa_directory')}
        return redirect('/brokers/compare/?' + urlencode([('broker', names[key.lower()]) for key in pair.split('-vs-') if key.lower() in names]))

    @app.get('/screener-facade/api/v1/columns/')
    @app.get('/screener-facade/api/v1/columns/<section>/')
    def screener_columns(section='columns'):
        with closing(get_conn()) as conn:
            symbols = [dict(row) for row in conn.execute('SELECT code,name,slug FROM wb_symbols ORDER BY code')]
        fields = ['symbol','price','change','open','high','low','volume','turnover']
        if section=='params':
            return jsonify(symbols=symbols)
        if section=='filters':
            return jsonify(filters=[dict(field=field,operators=['contains','equals'] if field=='symbol' else ['above','below','equal','between']) for field in fields])
        return jsonify(columns=[dict(name=field,type='string' if field=='symbol' else 'number',sortable=True) for field in fields])

    @app.get('/news/providers/dow-jones/')
    def dow_jones_news():
        with closing(get_conn()) as conn:
            articles = conn.execute("SELECT * FROM home_items WHERE href LIKE '/news/DJN_%' GROUP BY href").fetchall()
        return render_template('provider_headlines.html', articles=articles, active_nav='markets')

    @app.get('/support/')
    @app.get('/support/solutions/')
    @app.get('/support/solutions/<path:subject>/')
    def support_topic(subject=''):
        return redirect('/support/knowledge-base/')

    @app.get('/x/<snapshot>/')
    def chart_snapshot(snapshot):
        with closing(get_conn()) as conn:
            post = conn.execute('SELECT href FROM wb_posts WHERE id=? COLLATE NOCASE',(snapshot,)).fetchone()
            if post:
                return redirect(post[0])
        return render_template('company_boundary.html',title='Chart snapshot',active_nav='products')

    @app.get('/charting-library-docs/<path:section>/')
    @app.get('/pine-script-docs/<path:section>/')
    @app.get('/blog/<path:section>/')
    def public_document(section=None):
        name = (section or request.path.strip('/')).split('/')[-1]
        return render_template('company_boundary.html',title=name.replace('-', ' ').replace('_',' ').title(),active_nav='more')

    pages = ('advanced-charts advertising-info bounty brokerage-integration charting-library-docs charts-storage cme cookies-policy '
             'creator-program data-coverage disclaimer enum/ordered eurex gifts house-rules lightweight-charts mcp/docs moderators '
             'partner-program pine-facade pine-script-docs pine-script-freelancers share-your-love students tarot-reading tradetime '
             'trading-platform us-markets-bundle wizards security blog')
    for page in pages.split():
        app.add_url_rule('/'+page+'/', 'public_document', public_document)
