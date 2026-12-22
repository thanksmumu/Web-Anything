import json
import re
from contextlib import closing
from pathlib import Path
from flask import abort, jsonify, redirect, render_template, request, session
from datetime import datetime
from markupsafe import Markup


def install(app, get_conn):
    icons = json.loads((Path(app.static_folder) / 'wave2_b/icons.json').read_text())
    details = json.loads((Path(app.static_folder) / 'wave2_b/details.json').read_text())
    regional_dir = Path(app.static_folder) / 'wave2_b'
    added_regions = json.loads((regional_dir / 'regional.json').read_text())
    publication_metrics = json.loads((regional_dir / 'publication-metrics.json').read_text())

    def regional_record(conn, slug):
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='wb_regions'").fetchone():
            row = conn.execute('SELECT payload FROM wb_regions WHERE slug=?', (slug,)).fetchone()
            if row:
                return json.loads(row[0])
        if slug in added_regions:
            return added_regions[slug]
        return json.loads((Path(app.static_folder) / 'wave2_b/regions.json').read_text()).get(slug, {})

    public = json.loads((Path(app.static_folder) / 'wave2_b/b2/fixtures.json').read_text())

    def public_data(conn, key):
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='wb_public_data'").fetchone():
            row = conn.execute('SELECT payload FROM wb_public_data WHERE name=?',(key,)).fetchone()
            if row:
                return json.loads(row[0])
        return public[key]

    @app.before_request
    def wb_pine_screen():
        if request.endpoint!='pine_screen':
            return None
        with closing(get_conn()) as conn:
            icons=public_data(conn,'pine')
            empty_image=market_data(conn,'empty')['empty']
            index_logo=regional_record(conn,'usa')['groups'][0]['cards'][0]['logo']
            rows=conn.execute('''SELECT DISTINCT s.code,s.name,s.slug,s.bars FROM wb_symbols s
                                 JOIN wc_cards c ON c.link='/symbols/'||s.slug||'/'
                                 WHERE c.section='stocks-usa' ORDER BY s.code''').fetchall()
        return render_template('pine_screener_workspace.html',active_nav='products',icons=icons,
                               empty_image=empty_image,index_logo=index_logo,
                               stocks=[dict(code=row['code'],name=row['name'],slug=row['slug'],
                                            prices=[bar[3] for bar in json.loads(row['bars'])]) for row in rows])

    @app.get('/markets/<any(austria,belgium,canada,china,usa,"united-kingdom"):region>/', strict_slashes=False)
    def wb_country(region):
        slug = region.replace('-', '_')
        with closing(get_conn()) as conn:
            country = public_data(conn, 'china') if slug=='china' else regional_record(conn, slug)
            if slug == 'china':
                country['name'] = 'Mainland China'
                country['groups'][1]['link'] = '/markets/stocks-china/market-movers-all-stocks/'
            groups = country['groups']
            if slug == 'usa':
                stocks = conn.execute("SELECT * FROM wc_cards WHERE section='stocks-usa' ORDER BY position LIMIT 9").fetchall()
                groups.insert(1, dict(title='US stocks', cards=stocks))
        return render_template('markets_country.html', country=country, countries=['Entire world','USA','United Kingdom','Mainland China','Austria','Belgium','Canada'],
                               active_nav='markets',page=dict(path=request.path,slug=slug,title=country['name']))

    @app.get('/markets/stocks-china/', strict_slashes=False)
    @app.get('/markets/stocks-china/market-movers-all-stocks/', strict_slashes=False)
    @app.get('/markets/stocks-china/market-movers-<any(gainers,losers,active):ranking>/', strict_slashes=False)
    def wb_china_stocks(ranking='all-stocks'):
        with closing(get_conn()) as conn:
            flag = public_data(conn, 'china')['flag']
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name='wb_china_quotes'").fetchone():
                stocks = [json.loads(row[0]) for row in conn.execute('SELECT payload FROM wb_china_quotes ORDER BY code')]
            else:
                stocks = json.loads((regional_dir / 'china-stocks.json').read_text())
        return render_template('markets_china_stocks.html', stocks=stocks, flag=flag, active_nav='markets',
                               ranking=ranking,
                               page=dict(path=request.path, slug='china-stock-list', title='All Chinese stocks'))

    def market_data(conn, *names):
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='wb_market_data'").fetchone():
            catalog = json.loads((Path(app.static_folder) / 'wave2_b/markets.json').read_text())
            return {name: catalog[name] for name in names}
        placeholders = ','.join('?' for name in names)
        rows = conn.execute(f'SELECT name,payload FROM wb_market_data WHERE name IN ({placeholders})', names)
        return {name: json.loads(payload) for name, payload in rows}

    def quote_list(group, choice):
        slug = request.path.rstrip('/').split('/')[-1]
        with closing(get_conn()) as conn:
            if group=='currencies':
                pairs=public_data(conn,'major')['rows']
                areas={'Europe':['EUR','GBP','CHF'],'Asia':['JPY'],'Pacific':['AUD','NZD'],'Americas':['CAD','USD']}
                return [row for row in pairs if choice in ('Major','All currency pairs') or
                        any(code in row['ticker'] for code in areas.get(choice,[]))]
            if group == 'corporate-bonds':
                groups = market_data(conn, 'bonds')['bonds']
                records = next((entry['rows'] for entry in groups if entry['heading'] == choice), [])
                results = []
                for item in records:
                    ticker = item['link'].rstrip('/').split('-')[-1]
                    summary = item['summary'].partition(ticker)[2]
                    rate = re.match(r'[0-9.]+%', summary)
                    coupon = re.search(r'[0-9.]+%', item['label'])
                    date = re.search(r'\d{2}-[A-Z]{3}-\d{4}', item['label'])
                    metrics = ['—'] * 9
                    metrics[0] = rate.group() if rate else '—'
                    metrics[4] = coupon.group() if coupon else '—'
                    metrics[5] = datetime.strptime(date.group(), '%d-%b-%Y').date().isoformat() if date else '—'
                    if slug == 'rates-long-term':
                        metrics[0], metrics[4], metrics[5] = metrics[5], metrics[0], metrics[4]
                    results.append(dict(item, ticker=ticker, metrics=metrics))
                return results
            source = {'indices': 'indices-all', 'futures': 'quotes-all'}.get(group, slug)
            rows = [dict(row, metrics=json.loads(row['metrics'])) for row in conn.execute(
                'SELECT * FROM wc_quotes WHERE market=? ORDER BY rowid', (source,))]
        if group == 'futures':
            pattern = {'Metals': 'Copper|Gold|Silver|Platinum|Zinc|Alumin|Palladium|Cobalt|Metal',
                       'World indices': 'Index|S&P|Dow|Nasdaq|Nifty|Nikkei|Russell|Bovespa|DAX|FTSE',
                       'Interest rates': 'Treasury|Yield|Bond|Interest|SOFR|T-Bill|Repo Rate'}.get(choice)
            return [row for row in rows if pattern and re.search(pattern, row['label'], re.I)]
        if group == 'indices':
            tickers = {'US indices':'SPX DJI IXIC VIX NYA RUT RUA RUI SOX OSX XAX HGX',
                       'S&P sectors':'SPX S', 'Currency indices':'DXY EXY JXY BXY',
                       'Americas':'SPX DJI IXIC VIX NYA TSX IBOV MXNUAMPEGEN RUT XAX',
                       'Europe':'AEX BEL20 BELEX15 BET BUX DAX CAC40 FTMIB IBEX35 SMI SSMI UKX SX5E SXXP WIG20 OMXH25 OMXS30 OMXC25 PX1 N100',
                       'Asia':'000001 399001 FBMKLCI HSI IDX30 KOSPI NI225 NIFTY SENSEX SET STI XU100',
                       'Pacific':'XJO NZ50G AU200AUD', 'Middle East':'DFMGI TASI TA35', 'Africa':'SA40 EGX30'}
            return [row for row in rows if row['ticker'] in tickers.get(choice,'').split()]
        offset = 2 if slug == 'prices-highest-total-value-locked' else 0

        def metric(row, index):
            text = row['metrics'][index + offset].replace('−','-').replace(',','')
            number = re.match(r'([+-]?[\d.]+)\s*([TBMK]?)', text)
            return float(number[1]) * {'T':1e12,'B':1e9,'M':1e6,'K':1e3}.get(number[2],1) if number else 0

        if choice in ('Gainers','Losers'):
            sign = 1 if choice == 'Gainers' else -1
            return sorted((row for row in rows if metric(row,2)*sign > 0),key=lambda row:-sign*metric(row,2))
        if choice == 'DeFi coins':
            return [row for row in rows if 'DeFi' in row['metrics'][-2]]
        if choice in ('Large-cap','Small-cap'):
            rows = [row for row in rows if (metric(row,3) >= 1e10) == (choice == 'Large-cap')]
        if choice == 'Most volatile':
            return sorted(rows,key=lambda row:abs(metric(row,2)),reverse=True)
        index = {'Most expensive':1,'Most traded':4,'Lowest supply':5,'Highest supply':5,'Large-cap':3,'Small-cap':3}.get(choice)
        if index is None:
            return []
        return sorted(rows,key=lambda row:metric(row,index),reverse=choice not in ('Lowest supply','Small-cap'))

    @app.context_processor
    def market_context():
        if request.path.rstrip('/').split('/')[:2] != ['', 'markets']:
            return {}
        with closing(get_conn()) as conn:
            context = {'wb_list':quote_list, 'market_data': market_data(conn, 'long_term', 'investment_g', 'calendar', 'bonds', 'empty', 'flag')}
            if request.path.rstrip('/') == '/markets':
                stocks = conn.execute('''SELECT DISTINCT card.label,card.link,card.logo,symbol.bars FROM wc_cards card
                    JOIN wb_symbols symbol ON card.link='/symbols/'||symbol.slug||'/'
                    WHERE card.section='stocks-usa' AND (card.position<9 OR card.position BETWEEN 19 AND 30)''')
                sessions = [{}, {}]
                for stock in stocks:
                    bars = json.loads(stock['bars'])
                    if len(bars) < 2:
                        continue
                    for period, price in enumerate([bars[-1][3], bars[-1][0]]):
                        change = (price / bars[-2][3] - 1) * 100
                        sessions[period][stock['link']] = dict(label=stock['label'], link=stock['link'], logo=stock['logo'],
                                                               change=change, details=f'{change:+.2f}%')
                context['movers'] = {key: [sorted((row for row in rows.values() if row['change']*sign > 0),
                    key=lambda row: -sign*row['change'])[:6] for rows in sessions] for key, sign in [('gainers',1),('losers',-1)]}
            return context

    @app.get('/markets/world-economy/charts-global-trends/')
    def wb_trends():
        with closing(get_conn()) as conn:
            trends=public_data(conn,'trends')
        return render_template('markets_trends.html',trends=trends,group='world-economy',active_nav='markets',
                               page=dict(path=request.path,slug='charts-global-trends',title='Global Economy Maps and Trends'))

    @app.get('/markets/currencies/rates-major/')
    def wb_forex():
        with closing(get_conn()) as conn:
            data=public_data(conn,'major')
        meta=dict(heading='Rates',crumbs=['Markets','Forex market','Major'],description=data['description'],
                  pills=['All currency pairs','Major','Minor','Exotic','Americas','Europe','Asia','Pacific','Middle East','Africa'],
                  heads=['Symbol','Price','Chg %','Chg','Bid','Ask','High','Low','Tech rating'],
                  tabs=['Overview','Performance','Technicals'])
        return render_template('markets_quotes.html',group='currencies',active_nav='markets',meta=meta,
                               quotes=data['rows'],linked={'Major':'rates-major'},
                               page=dict(path=request.path.rstrip('/'),slug='rates-major',title=data['title']))

    @app.get('/markets/futures/quotes-metals/')
    @app.get('/markets/futures/quotes-energy/')
    @app.get('/markets/futures/quotes-currencies/')
    def wb_futures_quotes():
        slug = request.path.strip('/').split('/')[-1]
        name = slug.removeprefix('quotes-')
        with closing(get_conn()) as conn:
            dataset = public_data(conn,'metals') if name=='metals' else market_data(conn, name)[name]
            meta = json.loads(conn.execute("SELECT meta FROM wc_pages WHERE slug='quotes-agricultural'").fetchone()[0])
        meta['description'] = dataset['description']
        meta['crumbs'][-1] = name.title()
        return render_template('markets_quotes.html', group='futures', active_nav='markets', meta=meta,
                               quotes=dataset['rows'], linked={'All futures':'quotes-all', 'Agricultural':'quotes-agricultural'},
                               page=dict(path=request.path.rstrip('/'), slug=slug, title=dataset['title']))

    @app.get('/support/solutions/43000703396-drawing-tools-available-on-tradingview/')
    def wb_drawing_tools():
        with closing(get_conn()) as conn:
            article = market_data(conn, 'help')['help']
        return render_template('support_drawing.html', article=article, active_nav='more')

    def signed_in():
        return bool((session.get('user') or {}).get('signed_in'))

    @app.before_request
    def wb_protect():
        protected = request.endpoint in ('wb_change_post', 'wb_publish', 'wb_workspace_change')
        if request.endpoint == 'wc_action' and request.view_args.get('slug') in ('CoinJar', 'EdgeClear', 'Pepperstone'):
            protected = True
        if protected and not signed_in():
            return jsonify(error='auth_required'), 401

    @app.context_processor
    def wb_identity():
        return {'wb_signed': signed_in()}

    @app.get('/community-competitions/')
    def wb_contests():
        with closing(get_conn()) as conn:
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='wb_contests'").fetchone():
                contests = conn.execute('SELECT * FROM wb_contests ORDER BY id').fetchall()
            else:
                contests = conn.execute('''SELECT json_extract(value,'$[1]') AS title,json_extract(value,'$[2]') AS meta,
                                         json_extract(value,'$[3]') AS description,json_extract(value,'$[4]') AS dates
                                         FROM json_each(?) ORDER BY key''', (json.dumps(details['contests']),)).fetchall()
            return page('community_competitions_page', active_nav='community', contests=contests)

    @app.get('/earnings-calendar/')
    def wb_earnings():
        with closing(get_conn()) as conn:
            vectors = market_data(conn, 'earnings_icons')['earnings_icons']
        return render_template('earnings_calendar_page.html', active_nav='products', intro=details['earnings'],
                               vectors=vectors, page=dict(slug='earnings-calendar', path=request.path))

    @app.get('/broker/<slug>/open-account/')
    def wb_provider(slug):
        with closing(get_conn()) as conn:
            broker=conn.execute('SELECT * FROM wa_directory WHERE rtrim(href,\'/\')=? COLLATE NOCASE',('/broker/'+slug,)).fetchone()
        if not broker:
            abort(404)
        return render_template('broker_provider.html',broker=broker,active_nav='brokers')

    @app.get('/broker/OANDA/')
    @app.get('/broker/OKX/')
    def wb_featured_profile():
        slug=request.path.strip('/').split('/')[-1]
        with closing(get_conn()) as conn:
            broker=conn.execute('SELECT * FROM wa_directory WHERE name=?',(slug,)).fetchone()
            profile=public_data(conn,'broker_'+('okx' if slug=='OKX' else slug))
        return render_template('broker_featured.html',broker=broker,profile=profile,active_nav='brokers',
                               page=dict(path=request.path,slug=slug,title=slug))

    @app.get('/broker/Pepperstone/publications-minds/')
    def wb_pepperstone_minds():
        return wb_broker_section('Pepperstone')

    @app.get('/broker/EdgeClear/publications-scripts/')
    def wb_edgeclear_scripts():
        return wb_broker_section('EdgeClear')

    @app.get('/broker/OKX/publications-scripts/')
    def wb_okx_scripts():
        return wb_broker_section('OKX')

    @app.get('/broker/<slug>/reviews/')
    @app.get('/broker/<slug>/publications-ideas/')
    def wb_broker_section(slug):
        with closing(get_conn()) as conn:
            broker = conn.execute('SELECT * FROM wc_pages WHERE path=?', ('/broker/'+slug,)).fetchone()
            if not broker:
                return redirect('/brokers/')
            reviews = conn.execute('SELECT * FROM wc_reviews WHERE broker=? ORDER BY rowid', (slug,)).fetchall()
            breakdown = regional_record(conn,slug)
            breakdown['categories'] = [label for label in breakdown.get('categories', []) if label not in ('More', 'Leave a review')]
            if breakdown.get('reviews'):
                reviews = breakdown['reviews']
            if request.args.get('order') == 'recent':
                reviews = list(reversed(reviews))
            category = request.args.get('category','All categories')
            if category != 'All categories' and category in breakdown.get('categories',[]):
                keywords = [word[:5] for word in re.findall('[a-z]+',category.lower()) if len(word)>3]
                reviews = [row for row in reviews if any(word in row['body'].lower() for word in keywords)]
            publications=conn.execute('''SELECT p.* FROM wb_feed f JOIN wb_posts p ON p.id=f.post
                                         WHERE f.feed=? ORDER BY f.position''',('broker:'+slug,)).fetchall()
            if not publications:
                publications=public.get(slug+'Posts',[])
            if slug in ('Pepperstone','OKX') and request.path.rstrip('/').endswith('publications-ideas'):
                publications = [dict(post) for post in publications]
                signed = signed_in()
                personal = {}
                if signed:
                    personal = dict(conn.execute("SELECT post,count(*) FROM wb_comments WHERE author='demo_trader' GROUP BY post"))
                for post in publications:
                    metrics = publication_metrics.get(post['id'])
                    if metrics:
                        post.update(comments=metrics[0] + personal.get(post['id'], 0), instrument=metrics[2])
                    post['boosted'] = post.get('boosted', 0) if signed else 0
            if request.path.rstrip('/').endswith('publications-scripts'):
                publications=conn.execute("SELECT * FROM wb_posts WHERE author=? AND family='scripts'",(slug,)).fetchall()
            return page('broker_profile', page=broker, meta=json.loads(broker['meta']), reviews=reviews,
                        breakdown=breakdown, review_category=category,
                        publications=publications, minds=public_data(conn,'minds'), rating_star=public['star'],
                        section=request.path.strip('/').split('/')[-1], active_nav='brokers')

    def page(template, **values):
        if template=='scripts_feed':
            values['continuation'] = None
            if not request.args.get('type') and not request.args.get('open_source') and not request.args.get('saved') and not values['market']:
                with closing(get_conn()) as conn:
                    extra = conn.execute("SELECT * FROM wb_posts WHERE family='scripts' AND author<>'demo_trader' AND id NOT IN (SELECT post FROM wb_feed WHERE feed=?) ORDER BY rowid", ('scripts_editors_picks' if values['editors'] else 'scripts',)).fetchall()
                values['continuation']=request.path+'?more=1'
                if request.args.get('page')=='2':
                    values['posts']=extra
                elif request.args.get('more'):
                    values['posts']+=extra
                    values['continuation']=None
        return render_template(template + '.html', wb_icon=lambda key: Markup(icons.get(key, '')), **values)

    def symbol(conn, key):
        key = key.upper().replace(':', '-')[:80]
        result = conn.execute('SELECT * FROM wb_symbols WHERE slug=? OR code=? OR code=? ORDER BY slug=? DESC LIMIT 1',
                              (key, key, key.split('-')[-1], key)).fetchone()
        if not result:
            return None
        result = dict(result)
        for field in ('meta', 'bars', 'settings'):
            result[field] = json.loads(result[field])
        if not signed_in():
            result.update(settings={}, watched=0)
        return result

    def workspace(conn, current):
        return dict(current=current, symbols=[dict(row, watched=row['watched'] if signed_in() else 0) for row in conn.execute(
            'SELECT code,slug,name,logo,watched,round(json_extract(bars,"$[#-1][3]"),2) price,round(json_extract(bars,"$[#-2][3]"),2) prev FROM wb_symbols ORDER BY code')],
            objects=[dict(row) for row in conn.execute('SELECT * FROM wb_objects ORDER BY id DESC')] if signed_in() else [])

    @app.get('/chart/')
    def wb_chart():
        with closing(get_conn()) as conn:
            current = symbol(conn, request.args.get('symbol', 'AAPL')) or symbol(conn, 'AAPL')
            selected = request.args.get('indicator', '').strip()
            if selected:
                study = conn.execute("SELECT slug,title FROM wc_pages WHERE path LIKE '/script/%' AND slug=?", (selected,)).fetchone()
                if study:
                    current['indicator'] = dict(study)
                    settings = current.get('settings') or {}
                    current['settings'] = dict(settings, studies=list(dict.fromkeys([*settings.get('studies', []), study['title']])))
            return page('chart_workspace', active_nav='products', **workspace(conn, current))

    @app.get('/symbols/<slug>/')
    @app.get('/symbols/<slug>/<tab>/')
    def wb_symbol(slug, tab='overview'):
        with closing(get_conn()) as conn:
            current = symbol(conn, slug)
            if not current:
                return redirect('/search/?q=' + re.sub('[^a-zA-Z0-9]', '', slug))
            stories = conn.execute('SELECT * FROM wb_posts WHERE family="ideas" AND symbol=? ORDER BY rowid DESC LIMIT 6',
                                   (current['code'],)).fetchall()
            news = current['meta']['news'] or [[row['author'], row['title']] for row in conn.execute(
                "SELECT * FROM home_items WHERE section LIKE 'news%' ORDER BY description LIKE ? DESC LIMIT 8",
                ('%' + current['code'] + '%',))]
            headline_context = {}
            if current['meta'].get('headlines'):
                logo_map = {code:logo for code,logo in conn.execute('SELECT code,logo FROM wb_symbols WHERE logo!=""')}
                for provider, headline, href in current['meta']['headlines']:
                    found = conn.execute('SELECT age,logos FROM wa_stories WHERE href=? OR title=? ORDER BY length(logos) DESC LIMIT 1',(href,headline)).fetchone()
                    marks = list(filter(None,(found[1] or '').split(','))) if found else []
                    terms = headline.upper().replace('NASDAQ','NDX').replace('NVIDIA','NVDA').replace('S&P 500','SPX')
                    codes = [current['code'], *re.findall(r'\b[A-Z0-9]{2,8}\b',terms)]
                    marks.extend(logo_map[code] for code in codes if code in logo_map)
                    headline_context[href] = dict(marks=list(dict.fromkeys(marks))[:3], age=found[0] if found else '')
            return page('symbols_detail', headline_context=headline_context, active_nav='markets', tab='options' if tab=='options-chain' else tab,
                        breadth=details['breadth'].get(current['code'], []), stories=stories, news=news, **workspace(conn, current))

    @app.get('/api/wave2-b/bars/<code>')
    def wb_bars(code):
        with closing(get_conn()) as conn:
            current = symbol(conn, code)
            return jsonify(current['bars'] if current else [])

    @app.post('/api/wave2-b/workspace')
    def wb_workspace_change():
        body = request.get_json()
        action = body.get('action')
        with closing(get_conn()) as conn, conn:
            current = symbol(conn, body.get('code', ''))
            if not current:
                abort(400)
            code = current['code']
            value = body.get('value')
            if action == 'watch':
                conn.execute('UPDATE wb_symbols SET watched=1-watched WHERE code=?', (code,))
            elif action == 'save' and isinstance(value, dict) and len(json.dumps(value)) < 50000:
                conn.execute('UPDATE wb_symbols SET settings=? WHERE code=?', (json.dumps(value), code))
            elif action in ('alert','note','drawing') and isinstance(value, str) and 0 < len(value.strip()) <= 10000:
                conn.execute('INSERT INTO wb_objects(code,kind,value) VALUES(?,?,?)', (code, action, value.strip()))
            elif action == 'delete':
                conn.execute('DELETE FROM wb_objects WHERE id=?', (value,))
            elif action == 'clear':
                conn.execute("DELETE FROM wb_objects WHERE kind='drawing' AND code=?", (code,))
            else:
                abort(400)
            return jsonify(workspace(conn, symbol(conn, code)))

    @app.get('/ideas/<topic>/')
    def idea_topic(topic):
        with closing(get_conn()) as conn:
            posts = conn.execute("""SELECT * FROM wb_posts WHERE family='ideas' AND author!='demo_trader'
                AND (?=0 OR video=1) ORDER BY instr(replace(lower(title||description||symbol),' ',''),?)>0 DESC,
                CASE WHEN ? THEN rowid ELSE boosts END DESC LIMIT 24""",
                (int(bool(request.args.get('is_video'))),topic.replace('-', '').lower(),int(bool(request.args.get('sort'))))).fetchall()
            return page('ideas_feed', posts=posts, topic=topic, family='ideas', editors=False, market=False, active_nav='community')

    @app.get('/ideas/')
    @app.get('/ideas/editors-picks/')
    @app.get('/scripts/')
    @app.get('/scripts/editors-picks/')
    @app.get('/scripts/marketplace/')
    def wb_feed():
        family = request.path.split('/')[1]
        editors = 'editors-picks' in request.path
        market = 'marketplace' in request.path
        feed = family + ('_editors_picks' if editors else '')
        if family == 'ideas':
            if request.args.get('is_video'):
                feed += '_video'
            elif not editors and request.args.get('sort'):
                feed += '_recent'
        with closing(get_conn()) as conn:
            if request.args.get('saved'):
                rows = conn.execute('SELECT * FROM wb_posts WHERE family=? AND saved=1', (family,)).fetchall() if signed_in() else []
            elif family=='ideas' and request.args.get('market') in ('stocks-usa','cryptocurrencies','currencies','futures'):
                section={'stocks-usa':'stocks','cryptocurrencies':'crypto','currencies':'forex','futures':'futures'}[request.args['market']]
                rows=conn.execute('''SELECT wb_posts.* FROM wb_posts JOIN home_items ON home_items.href=wb_posts.source_href
                                     WHERE home_items.section=? ORDER BY home_items.id''',(section,)).fetchall()
                if request.args.get('is_video'):
                    rows=[row for row in rows if row['video']]
                if request.args.get('sort'):
                    rows=sorted(rows,key=lambda row:row['stamp'].endswith('ago'),reverse=True)
            else:
                rows = conn.execute('SELECT * FROM wb_feed JOIN wb_posts ON post=id WHERE feed=? ORDER BY position', (feed,)).fetchall()
            if market:
                rows = [row for row in rows if row['kind'] == 'Indicator' and not row['picked']]
            if family == 'scripts' and request.args.get('sort'):
                def age(row):
                    stamp = re.sub(r'^Updated\s+', '', (row['stamp'] or '').strip(), flags=re.I)
                    relative = re.search(r'(\d+) (minute|hour|day|week)', stamp)
                    if relative:
                        return int(relative[1]) * {'minute':1,'hour':60,'day':1440,'week':10080}[relative[2]]
                    if stamp == 'Just now':
                        return 0
                    if stamp.lower() == 'yesterday':
                        return 1440
                    try:
                        return (datetime(2026,12,17,19,24)-datetime.strptime(stamp+' 2026','%b %d %Y')).total_seconds()/60
                    except ValueError:
                        return float('inf')
                rows = sorted(rows, key=age)
            if request.args.get('open_source'):
                rows = [row for row in rows if row['id'] in details['open_scripts']]
            kind = request.args.get('type')
            kind = {'education':'Educational ideas','trading':'Trading ideas'}.get(kind,kind)
            if kind:
                rows = [row for row in rows if (row['kind'] != 'Education' if kind == 'Trading ideas' else
                        row['kind'] == {'Educational ideas':'Education','Strategies':'Strategy','Libraries':'Library','Indicators':'Indicator'}.get(kind))]
            if not signed_in():
                rows = [dict(row, boosted=0, saved=0, following=0) for row in rows if row['author']!='demo_trader']
            return page('scripts_feed' if family=='scripts' else 'ideas_feed', active_nav='community', family=family, editors=editors, market=market, posts=rows)

    @app.get('/chart/<ticker>/<slug>/')
    @app.get('/scripts/view/<slug>/')
    def wb_story(slug, ticker=None):
        with closing(get_conn()) as conn:
            if not ticker and request.path.startswith('/scripts/view/'):
                script=conn.execute("SELECT path FROM wc_pages WHERE path LIKE '/script/%' AND substr(slug,1,8)=?",(slug[:8],)).fetchone()
                if script:
                    return redirect(script['path']+'/')
            entry = conn.execute('SELECT * FROM wb_posts WHERE id=?', (slug[:8],)).fetchone()
            if not entry and ticker:
                entry=next((dict(post,family='ideas',label=post['symbol'],kind='',boosted=0,saved=0,following=0)
                            for name in ('CoinJar','EdgeClear','Pepperstone') for post in public[name+'Posts']
                            if post['id']==slug[:8]),None)
            if not entry:
                return redirect('/ideas/' if ticker else '/scripts/')
            if entry['id']=='OnpsZufw':
                entry=dict(entry,description=details['article'])
            if not signed_in():
                if entry['author']=='demo_trader':
                    abort(404)
                entry = dict(entry, boosted=0, saved=0, following=0)
            replies = conn.execute('SELECT * FROM comments WHERE post_id=? ORDER BY author="demo_trader" DESC,rowid', (entry['id'],)).fetchall()
            content = conn.execute('SELECT blocks FROM publication_content WHERE post_id=?',(entry['id'],)).fetchone()
            if not signed_in():
                replies = [row for row in replies if row['author']!='demo_trader']
            readout = conn.execute('SELECT data FROM publication_readouts WHERE post=?', (entry['id'],)).fetchone()
            return page('chart_story', readout=json.loads(readout[0]) if readout else None, active_nav='community', post=entry, replies=replies, blocks=json.loads(content[0]) if content else [],
                        current=symbol(conn, entry['symbol']) or symbol(conn, 'AAPL'))

    @app.post('/api/wave2-b/posts/<key>')
    def wb_change_post(key):
        action = request.form.get('action')
        with closing(get_conn()) as conn, conn:
            entry = conn.execute('SELECT * FROM wb_posts WHERE id=?', (key,)).fetchone()
            if not entry:
                abort(404)
            if action in ('saved', 'boosted'):
                conn.execute(f'UPDATE wb_posts SET {action}=1-{action} WHERE id=?', (key,))
                if entry['family']=='scripts':
                    column='favorite' if action=='saved' else 'boosted'
                    conn.execute(f'UPDATE wc_pages SET {column}=? WHERE substr(slug,1,8)=?',(1-entry[action],key))
                if action == 'boosted':
                    conn.execute('UPDATE home_items SET boosted=(SELECT boosted FROM wb_posts WHERE id=?) WHERE href=?', (key, entry['source_href']))
            elif action == 'following':
                conn.execute('UPDATE wb_posts SET following=? WHERE author=?', (1-entry['following'], entry['author']))
            elif action == 'comment' and request.form.get('body','').strip():
                conn.execute("INSERT INTO comments VALUES(lower(hex(randomblob(8))),?,'demo_trader',?)", (key, request.form['body'].strip()[:4000]))
                conn.execute('UPDATE wb_posts SET comments=comments+1 WHERE id=?', (key,))
            else:
                abort(400)
            return jsonify(dict(conn.execute('SELECT * FROM wb_posts WHERE id=?', (key,)).fetchone()))

    @app.post('/api/wave2-b/publish')
    def wb_publish():
        family = 'scripts' if request.form.get('family') == 'scripts' else 'ideas'
        title = request.form.get('title','').strip()[:150]
        description = request.form.get('description','').strip()[:20000]
        with closing(get_conn()) as conn, conn:
            current = symbol(conn, request.form.get('symbol','AAPL'))
            if not current or not title or not description:
                return jsonify(error='Select a symbol and enter a title and description.'), 400
            key = 'user%04d' % (conn.execute('SELECT count(*) FROM wb_posts').fetchone()[0]+1)
            path = ('/scripts/view/' if family == 'scripts' else '/chart/'+current['code']+'/')+key+'/'
            conn.execute('''INSERT INTO wb_posts(id,family,href,title,description,author,stamp,symbol,label,logo,kind)
                VALUES(?,?,?,?,?,'demo_trader','Just now',?,?,?,?)''', (key,family,path,title,description,current['code'],current['name'],current['logo'],request.form.get('kind','')[:30]))
            conn.execute('INSERT INTO wb_feed VALUES(?,?,?)', (family,key,-int(key[4:])))
            return jsonify(href=path)

    @app.get('/yield-curves/')
    def wb_curves():
        with closing(get_conn()) as conn:
            curves = [dict(row) for row in conn.execute('SELECT * FROM wb_curves ORDER BY id')]
            for curve in curves:
                curve['rates'] = json.loads(curve['rates'])
            return page('yield_curves_chart', curves=curves, active_nav='products')
