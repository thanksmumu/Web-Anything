import json
import secrets
from datetime import datetime
from contextlib import closing
from pathlib import Path
from markupsafe import Markup

from flask import abort, jsonify, render_template, request, redirect, session


def install(app, get_conn):
    original_intro = app.view_functions.get('product_intro')

    def wc_product_intro():
        section = request.path.strip('/')
        if section == 'features':
            return render_template('features_overview.html', active_nav='products', dark_header=True)
        if section == 'wall-of-love':
            with closing(get_conn()) as conn:
                photos = conn.execute('SELECT image, credit FROM wc_wall_photos ORDER BY position').fetchall()
            return render_template('wall_of_love_gallery.html', photos=photos, active_nav='more', dark_header=True)
        return original_intro()

    if original_intro:
        app.view_functions['product_intro'] = wc_product_intro

    def wc_plans():
        with closing(get_conn()) as conn:
            plans = conn.execute('SELECT * FROM subscription_plans ORDER BY annual').fetchall()
        return render_template('pricing_overview.html', active_nav='products', pricing=True,
                               dark_header=True, plans=plans)

    if 'plans_boundary' in app.view_functions:
        app.view_functions['plans_boundary'] = wc_plans

    def wc_provider_story():
        route = request.path.rstrip('/') + '/'
        with closing(get_conn()) as conn:
            record = conn.execute('SELECT title, provider, content FROM wc_article_details WHERE route=?',
                                  (route,)).fetchone()
            if not record:
                abort(404)
            article = dict(json.loads(record[2]), title=record[0], provider=record[1])
            context = conn.execute('SELECT tags FROM article_context WHERE route=?',(route,)).fetchone()
            article['tags'] = json.loads(context[0]) if context else []
            latest = [dict(href=href, title=title, provider=provider, age=age, marks=logos.split(',')[:3])
                      for href,title,provider,age,logos in conn.execute('''SELECT href,title,provider,age,logos
                          FROM wa_stories WHERE href!=? AND provider!='' AND age!='' AND logos!=''
                          GROUP BY href ORDER BY min(rowid) LIMIT 15''',(route,))]
            related = [dict(json.loads(content), route=path, title=title) for path,title,content in conn.execute(
                'SELECT route,title,content FROM wc_article_details WHERE provider=? AND route!=? ORDER BY rowid LIMIT 6',
                (article['provider'],route))]
            def posted_at(story):
                try:
                    return datetime.strptime(story['time'].split(' GMT')[0], '%b %d, %Y, %H:%M')
                except (ValueError, AttributeError):
                    return datetime.min

            related.sort(key=posted_at, reverse=True)
            reference = max(map(posted_at, [article, *related]))
            for story in related:
                story['marks'] = list(dict.fromkeys(logo for symbol in story['symbols'] for logo in symbol['logos'] if logo))[:5]
                minutes = int((reference - posted_at(story)).total_seconds() // 60)
                if not minutes:
                    story['age'] = 'Just now'
                elif minutes < 1440:
                    amount, unit = (minutes, 'minute') if minutes < 60 else (minutes // 60, 'hour')
                    story['age'] = f'{amount} {unit}{"s" if amount != 1 else ""} ago'
                else:
                    story['age'] = story['time']
            comparisons = []
            for item in article['symbols']:
                quote = conn.execute('SELECT slug,bars FROM wb_symbols WHERE slug=? OR code=? LIMIT 1',
                                     (item['slug'],item['code'])).fetchone()
                if not quote:
                    continue
                item['slug'] = quote[0]
                values = [bar[3] for bar in json.loads(quote[1])[-100:]]
                if len(values)>1 and values[0]:
                    comparisons.append(dict(item,returns=[round(100*(price/values[0]-1),3) for price in values]))
        return render_template('news_provider_detail.html', article=article, related=related,
                               latest=latest,
                               comparisons=comparisons, active_nav='markets')

    press = json.loads((Path(app.static_folder) / 'wave2_c/article_details.json').read_text())
    for index, route in enumerate(press['articles']):
        app.add_url_rule(route, 'wc_provider_' + str(index), wc_provider_story, strict_slashes=False)

    @app.get('/news/business_wire:dfc0562d42977:0-schwab-announces-its-winter-business-update/',strict_slashes=False)
    def wc_wire_story():
        with closing(get_conn()) as conn:
            row = conn.execute("SELECT content FROM wc_surface_data WHERE name='section:wire'").fetchone()
            if not row:
                abort(404)
            return render_template('news_wire_article.html',article=json.loads(row[0]),active_nav='markets')

    @app.context_processor
    def wc_symbol_sections():
        if request.endpoint != 'wb_symbol':
            return {}
        slug = request.view_args['slug']
        with closing(get_conn()) as conn:
            row = conn.execute('SELECT content FROM wc_surface_data WHERE name=?',('section:'+slug,)).fetchone()
            if not row:
                return {}
            section = json.loads(row[0])
            cards = []
            for idea in section.get('ideas',[]):
                record = conn.execute('SELECT * FROM wb_posts WHERE id=?',(idea['id'],)).fetchone()
                if record:
                    cards.append(dict(record) if signed_in() else dict(record,boosted=0,saved=0,following=0))
            return {'instrument_section':section,'instrument_ideas':cards}

    extra_icons = json.loads((Path(app.static_folder)/'wave2_c/extensions.json').read_text())['icons']
    app.jinja_env.globals['surface_icon'] = lambda name: Markup(extra_icons.get(name, ''))

    @app.after_request
    def wc_crypto_columns(response):
        if request.path.rstrip('/') != '/crypto-coins-screener' or response.status_code != 200 or response.mimetype != 'text/html':
            return response
        html = response.get_data(as_text=True)
        start = html.find('<div class="wc-squares">')
        end = html.find('</div>', start)
        if start >= 0 and end > start:
            response.set_data(html[:start] + render_template('crypto_coins_screener_tabs.html') + html[end+6:])
        return response

    @app.get('/scripts/page-<int:number>/', defaults={'editors': False})
    @app.get('/scripts/editors-picks/page-<int:number>/', defaults={'editors': True})
    def wc_script_page(number, editors):
        base = '/scripts/editors-picks/' if editors else '/scripts/'
        return redirect(base + '?page=' + str(number))

    @app.context_processor
    def wc_surface_context():
        if request.endpoint not in ('wb_symbol', 'wb_feed', 'wb_story'):
            return {}
        with closing(get_conn()) as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='wc_surface_data'").fetchone():
                return {}
            if request.endpoint == 'wb_feed':
                if not request.path.startswith('/scripts/') or 'marketplace' in request.path:
                    return {}
                if any(request.args.get(field) for field in ('saved','open_source','type','sort')):
                    return {}
                feed = 'scripts_editors-picks' if 'editors-picks' in request.path else 'scripts'
                number = min(4, max(1, request.args.get('page', 1, type=int)))
                expanded = bool(request.args.get('more'))
                end = min(4, number + int(expanded))
                rows = []
                if number == 1:
                    rows = conn.execute('''SELECT post.* FROM wb_feed AS listing JOIN wb_posts AS post
                        ON listing.post=post.id WHERE listing.feed=? ORDER BY listing.position''',
                        (feed.replace('-', '_'),)).fetchall()
                rows += conn.execute('''SELECT post.* FROM wc_script_positions AS listing JOIN wb_posts AS post
                    ON listing.post=post.id WHERE listing.feed=? AND listing.page BETWEEN ? AND ?
                    ORDER BY listing.page,listing.position''', (feed,number,end)).fetchall()
                if not signed_in():
                    rows = [dict(row,boosted=0,saved=0,following=0) for row in rows if row['author']!='demo_trader']
                return {'script_rows':rows,'page_number':number,'page_end':end,'social_icons':[name for name in extra_icons if name!='options']}
            key = request.view_args.get('slug','')
            if request.endpoint == 'wb_story':
                key = key[:8]
            row = conn.execute('SELECT content FROM wc_surface_data WHERE name=?',(key,)).fetchone()
            if not row:
                return {}
            surface = json.loads(row[0])
            if key in ('OnpsZufw', 'EormPnIs'):
                boosted = {record[0] for record in conn.execute(
                    'SELECT position FROM wc_reply_boosts WHERE publication=?', (key,))} if signed_in() else set()
                for position, reply in enumerate(surface['comments']):
                    reply.update(position=position, boosted=position in boosted)
            return {'surface':surface}
    def screen_owner():
        if signed_in():
            return 'account:' + session['user']['username']
        return session.setdefault('reading_id',secrets.token_hex(16))

    icons = json.loads((Path(app.static_folder)/'wave2_c/publications.json').read_text())['icons']
    community_icons = json.loads((Path(app.static_folder)/'wave2_c/community.json').read_text())['icons']
    app.jinja_env.globals['community_icon'] = lambda name: Markup(community_icons.get(name, ''))
    app.jinja_env.globals['wc_icon'] = lambda name: Markup(icons.get(name,''))

    def signed_in():
        return bool((session.get('user') or {}).get('signed_in'))

    def product(conn,name):
        return json.loads(conn.execute('SELECT content FROM wc_products WHERE name=?',(name,)).fetchone()[0])

    @app.context_processor
    def community_context():
        if request.endpoint not in ('wb_contests', 'wb_story', 'wb_chart'):
            return {}
        with closing(get_conn()) as conn:
            if request.endpoint == 'wb_chart':
                posts = conn.execute('''SELECT * FROM wb_posts WHERE family='ideas' AND cover<>''
                                        AND author<>'demo_trader' ORDER BY rowid LIMIT 10''').fetchall()
                discussions = conn.execute("SELECT content FROM wc_products WHERE name='chart-discussions'").fetchone()
                return {'recommendations': posts, 'discussions': json.loads(discussions[0]) if discussions else []}
            if request.endpoint == 'wb_contests':
                name = 'contest-directory'
            else:
                key = request.view_args['slug'][:8]
                name = 'publication-' + key
            row = conn.execute('SELECT content FROM wc_products WHERE name=?', (name,)).fetchone()
            if not row:
                return {}
            content = json.loads(row[0])
            if request.endpoint == 'wb_contests':
                return {'contest_directory': content}
            boosted = set()
            if signed_in():
                boosted = {record[0] for record in conn.execute(
                    'SELECT position FROM wc_reply_boosts WHERE publication=?', (key,))}
            for position, reply in enumerate(content['comments']):
                reply.update(position=position, boosted=position in boosted)
            return {'publication': content}

    @app.get('/api/wave2-c/topics')
    def wc_publication_topic():
        with closing(get_conn()) as conn:
            rows = conn.execute('''WITH publications AS (
                SELECT name,content FROM wc_products UNION ALL
                SELECT 'publication-' || name,content FROM wc_surface_data WHERE name IN ('OnpsZufw','EormPnIs'))
                SELECT DISTINCT post.href, post.title FROM publications AS product
                JOIN wb_posts AS post ON product.name='publication-' || post.id
                JOIN json_each(product.content,'$.tags') AS tag WHERE tag.value=? ORDER BY post.title''',
                (request.args.get('tag'),))
            return jsonify([dict(row) for row in rows])

    @app.post('/api/wave2-c/replies/<key>/<int:position>/boost')
    def wc_reply_boost(key, position):
        if not signed_in():
            abort(401)
        with closing(get_conn()) as conn, conn:
            if key in ('OnpsZufw','EormPnIs'):
                row = conn.execute('SELECT content FROM wc_surface_data WHERE name=?', (key,)).fetchone()
            else:
                row = conn.execute('SELECT content FROM wc_products WHERE name=?', ('publication-' + key,)).fetchone()
            if not row or position >= len(json.loads(row[0])['comments']):
                abort(404)
            removed = conn.execute('DELETE FROM wc_reply_boosts WHERE publication=? AND position=?',
                                   (key, position)).rowcount
            if not removed:
                conn.execute('INSERT INTO wc_reply_boosts VALUES(?,?)', (key, position))
            return jsonify(boosted=not removed)

    @app.get('/brokers/compare/', strict_slashes=False)
    def wc_compare():
        with closing(get_conn()) as conn:
            brokers = conn.execute("SELECT * FROM wa_directory ORDER BY name='OKX' DESC,id").fetchall()
            return render_template('brokers_compare.html',brokers=brokers,active_nav='brokers')

    @app.get('/cex-screener/', strict_slashes=False)
    @app.get('/etf-screener/', strict_slashes=False)
    @app.get('/dividend-calendar/', strict_slashes=False)
    def wc_product():
        name = request.path.strip('/')
        with closing(get_conn()) as conn:
            content = product(conn,name)
        if name=='dividend-calendar':
            return render_template('dividend_calendar_page.html',page={'slug':name,'path':request.path},guide=content,active_nav='products')
        return render_template('cex_screener_page.html',product=content,etf=name=='etf-screener',active_nav='products')

    @app.context_processor
    def wc_ideas():
        if request.path.rstrip('/') not in ('/ideas','/ideas/editors-picks') or any(request.args.get(key) for key in ('is_video','type','sort','saved','market')):
            return {}
        feed = 'ideas_editors_picks' if 'editors-picks' in request.path else 'ideas'
        with closing(get_conn()) as conn:
            extra = conn.execute('''SELECT * FROM wb_posts WHERE family='ideas' AND author!='demo_trader'
                AND id NOT IN (SELECT post FROM wb_feed WHERE feed=?) ORDER BY picked DESC,rowid''',(feed,)).fetchall()
        if not signed_in():
            extra = [dict(row,boosted=0,saved=0,following=0) for row in extra]
        pages = 1+(len(extra)+23)//24
        current = max(1,min(pages,request.args.get('page',1,type=int)))
        return dict(wc_more=extra,wc_pages=pages,wc_current=current)

    @app.get('/script/<slug>/', strict_slashes=False)
    @app.get('/broker/<slug>/', strict_slashes=False)
    @app.get('/markets/', strict_slashes=False)
    @app.get('/markets/<path:slug>/', strict_slashes=False)
    @app.get('/bond-screener/', strict_slashes=False)
    @app.get('/ipo-calendar/', strict_slashes=False)
    def wc_page(slug=None):
        path = request.path.rstrip('/')
        family = path.split('/')[1]
        with closing(get_conn()) as conn:
            row = conn.execute('SELECT * FROM wc_pages WHERE path=? COLLATE NOCASE', (path,)).fetchone()
            sections = [dict(item) for item in conn.execute('SELECT * FROM wc_sections ORDER BY rowid')]
            category = None
            if not row and family == 'broker':
                broker = conn.execute('SELECT * FROM wa_directory WHERE rtrim(href,"/")=? COLLATE NOCASE',(path,)).fetchone()
                if broker:
                    return render_template('brokers_info.html',broker=broker,active_nav='brokers')
            if not row and family == 'script':
                return app.view_functions['wb_story'](slug)
            if not row and family == 'markets' and slug:
                group, _, view = slug.strip('/').partition('/')
                if group in ('usa','stocks'):
                    return redirect('/markets/stocks-usa/')
                if group=='stocks-usa' and view=='sectorandindustry-sector':
                    return redirect('/screener/?view=sectorandindustry-sector')
                if view in ('ideas','news'):
                    return redirect('/'+view+'/?market='+group)
                if group=='cryptocurrencies' and view=='global-charts':
                    return redirect('/markets/cryptocurrencies/dominance/')
                if view.startswith(('prices-', 'market-movers-', 'worlds-')):
                    return redirect(('/crypto-screener/' if group=='cryptocurrencies' else '/screener/')+'?view='+view)
                category = next((item for item in sections if item['slug'] == slug.strip('/')), None)
                if category:
                    row = conn.execute("SELECT * FROM wc_pages WHERE slug='markets'").fetchone()
            if not row:
                abort(404)
            page = dict(row)
            key = page['slug']
            meta = json.loads(page['meta'])
            options = dict(page=page,meta=meta,sections=sections,category=category,
                           active_nav={'broker':'broker','script':'community','bond-screener':'products',
                                       'ipo-calendar':'products'}.get(family,'markets'))
            if family == 'script':
                template = 'script_detail'
                options['active_nav'] = ''
                if key.startswith('3iB9D4Bl'):
                    record = conn.execute('SELECT blocks FROM publication_content WHERE post_id=?',(key[:8],)).fetchone()
                    options['article_blocks'] = json.loads(record[0]) if record else []
                if not signed_in():
                    page.update(favorite=0,boosted=0,following=0)
                options['comments'] = conn.execute('SELECT * FROM wc_comments WHERE slug=? ORDER BY id DESC',(key,)).fetchall()
                if not signed_in():
                    options['comments'] = [dict(row,boosted=0) for row in options['comments'] if row['author']!='demo_trader']
                options['count'] = int(meta['comments'] or 0) + sum(item['author']=='demo_trader' for item in options['comments'])
            elif family == 'broker':
                template = 'broker_profile'
                options['reviews'] = conn.execute('SELECT * FROM wc_reviews WHERE broker=? ORDER BY rowid',(key,)).fetchall()
            elif key == 'ipo-calendar':
                template = 'ipo_calendar_page'
            elif key == 'bond-screener':
                template = 'bond_screener_page'
                options['screens'] = {item['name']:json.loads(item['filters']) for item in conn.execute('SELECT * FROM wc_screens WHERE owner=? ORDER BY name',(screen_owner(),))}
                options['bonds'] = [dict(item,metrics=json.loads(item['metrics'])) for item in conn.execute(
                    "SELECT * FROM wc_quotes WHERE market='rates-investment-grade'")]
            elif key == 'markets':
                template = 'markets_overview'
                options['countries'] = product(conn,'countries')
                if category:
                    if category['slug'] in ('stocks-usa','indices','currencies','cryptocurrencies','futures'):
                        options['collections'] = product(conn,category['slug'])
                    section_name = {'stocks-usa':'stocks','cryptocurrencies':'crypto','currencies':'forex'}.get(category['slug'],category['slug'])
                    options['ideas'] = conn.execute('''SELECT DISTINCT post.* FROM wb_posts post JOIN home_items item
                        ON item.href=post.source_href WHERE item.section=? AND post.family='ideas' ORDER BY item.id LIMIT 6''',(section_name,)).fetchall()
                    if not options['ideas']:
                        options['ideas'] = conn.execute("SELECT * FROM wb_posts WHERE family='ideas' AND picked=1 AND author!='demo_trader' LIMIT 6").fetchall()
                    if request.args.get('ideas')=='recent':
                        options['ideas'] = list(reversed(options['ideas']))
                    elif request.args.get('ideas')=='video':
                        options['ideas'] = [post for post in options['ideas'] if post['video']]
                options['sectors']=conn.execute('SELECT * FROM market_sectors').fetchall()
                options['growth']=conn.execute('SELECT * FROM economy_growth ORDER BY rowid').fetchall()
                options['listings']=conn.execute("SELECT * FROM home_items WHERE section='ipo'").fetchall()
                for section in sections:
                    section['cards'] = conn.execute('SELECT * FROM wc_cards WHERE section=? ORDER BY position',(section['slug'],)).fetchall()
            else:
                template = 'markets_quotes'
                options['group'] = page['path'].split('/')[2]
                options['linked'] = {'Investment grade':'rates-investment-grade','Long-term':'rates-long-term',
                    'All coins':'prices-all','Total value locked rank':'prices-highest-total-value-locked',
                    'All futures':'quotes-all','Agricultural':'quotes-agricultural',
                    'All indices':'quotes-all','Major world indices':'quotes-major'}
                options['quotes'] = [dict(item,metrics=json.loads(item['metrics'])) for item in conn.execute(
                    'SELECT * FROM wc_quotes WHERE market=? ORDER BY rowid',(key,))]
            return render_template(template+'.html', **options)

    @app.post('/api/wave2-c/<slug>')
    def wc_action(slug):
        if not signed_in() and not (slug=='bond-screener' and request.form.get('action') in ('save','delete')):
            return jsonify(error='auth_required'),401
        action = request.form.get('action')
        with closing(get_conn()) as conn, conn:
            if not conn.execute('SELECT 1 FROM wc_pages WHERE slug=?',(slug,)).fetchone():
                abort(404)
            if action in ('favorite','boosted','following'):
                conn.execute(f'UPDATE wc_pages SET {action}=1-{action} WHERE slug=?',(slug,))
                field='saved' if action=='favorite' else action
                conn.execute(f'''UPDATE wb_posts SET {field}=(SELECT {action} FROM wc_pages WHERE slug=?)
                                  WHERE family='scripts' AND id=?''',(slug,slug[:8]))
                if action=='boosted':
                    conn.execute('''UPDATE home_items SET boosted=(SELECT boosted FROM wc_pages WHERE slug=?)
                                    WHERE href=(SELECT source_href FROM wb_posts WHERE id=?)''',(slug,slug[:8]))
            elif action == 'comment':
                body = request.form.get('body','').strip()[:4000]
                if not body:
                    abort(400)
                conn.execute("INSERT INTO wc_comments(slug,author,stamp,body) VALUES(?,'demo_trader','Just now',?)",(slug,body))
                conn.execute("UPDATE wb_posts SET comments=comments+1 WHERE id=? AND family='scripts'",(slug[:8],))
            elif action == 'reply-boost':
                conn.execute('UPDATE wc_comments SET boosted=1-boosted WHERE id=? AND slug=?',(request.form.get('id'),slug))
            elif slug == 'bond-screener' and action in ('save','delete'):
                name = request.form.get('name','').strip()[:70]
                if not name:
                    abort(400)
                if action == 'save':
                    filters = request.form.getlist('filters')[:20]
                    conn.execute('INSERT OR REPLACE INTO wc_screens(owner,name,filters) VALUES(?,?,?)',(screen_owner(),name,json.dumps(filters)))
                else:
                    conn.execute('DELETE FROM wc_screens WHERE owner=? AND name=?',(screen_owner(),name))
            else:
                abort(400)
            return jsonify(dict(conn.execute('SELECT favorite,boosted,following FROM wc_pages WHERE slug=?',(slug,)).fetchone()))
