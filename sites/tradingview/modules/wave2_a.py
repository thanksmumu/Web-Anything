from contextlib import closing

import json
import secrets
import os
from werkzeug.security import check_password_hash
from flask import abort, jsonify, render_template, request, session, redirect


def visitor():
    user = session.get('user') or {}
    if user.get('signed_in') and user.get('username'):
        return 'account:' + user['username']
    if 'reading_id' not in session:
        session['reading_id'] = secrets.token_hex(16)
    return session['reading_id']


def bookmark(conn, target):
    key = (visitor(), target)
    removed = conn.execute('DELETE FROM wa_bookmarks WHERE visitor=? AND target=?', key)
    if not removed.rowcount:
        conn.execute('INSERT INTO wa_bookmarks VALUES(?,?)', key)
    return not removed.rowcount


def install(app, get_conn):
    @app.get('/free-charting-libraries/')
    def chart_library_directory():
        return wa_landing_page()

    @app.before_request
    def wa_landing_page():
        family = {'/social-network': 'social_network', '/widget': 'widget',
                  '/free-charting-libraries': 'free_charting_libraries'}.get(request.path.rstrip('/'))
        if not family or request.method not in ('GET', 'HEAD'):
            return None
        with closing(get_conn()) as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='wa_landing'").fetchone():
                return None
            section = conn.execute('SELECT * FROM wa_landing WHERE family=?', (family,)).fetchone()
            if not section:
                return None
            items = conn.execute('SELECT * FROM wa_landing_items WHERE family=? ORDER BY position',
                                 (family,)).fetchall()
        widget_groups = {}
        if family == 'widget':
            labels = {'charts': 'Charts', 'watchlists': 'Watchlists', 'tickers': 'Tickers',
                      'heatmaps': 'Heatmaps & screeners', 'screeners': 'Heatmaps & screeners',
                      'symbol-details': 'Symbol details', 'news': 'Market news',
                      'calendars': 'Economic events'}
            for item in items:
                category = item['target'].removeprefix('/widget-docs/widgets/').split('/', 1)[0]
                widget_groups.setdefault(labels.get(category, 'Widgets'), []).append(item)
        return render_template(family + '_landing.html', section=section, items=items,
                               widget_groups=widget_groups,
                               active_nav='community' if family == 'social_network' else 'more',
                               dark_header=True)

    def account():
        user = session.get('user') or {}
        return user.get('username') if user.get('signed_in') else None

    @app.post('/api/wave2-a/login')
    def wa_login():
        password_hash = app.config.get('LOCAL_TRADER_PASSWORD_HASH') or os.environ.get('LOCAL_TRADER_PASSWORD_HASH')
        if not password_hash or request.form.get('username', '').strip() != 'demo_trader' or not check_password_hash(
                password_hash, request.form.get('password', '')):
            return jsonify(error='Invalid username or password'), 401
        session.clear()
        session['user'] = {'username':'demo_trader', 'name':'Alex Rivera', 'signed_in':True}
        session.permanent = 'remember' in request.form
        return jsonify(ok=True)

    @app.post('/api/wave2-a/logout')
    def wa_logout():
        session.clear()
        return jsonify(ok=True)

    def publication_state(conn, post):
        row = dict(post)
        stats = conn.execute('SELECT count(*), coalesce(max(username=?),0) FROM wa_boosts WHERE publication=?',
                             (account(), row['id'])).fetchone()
        row['boosted'] = stats[1]
        row['boosts'] += stats[0] - stats[1]
        return row

    @app.get('/heatmap/<any(crypto,etf,stock):market>/')
    def wa_heatmap(market):
        with closing(get_conn()) as conn:
            options = conn.execute('SELECT choices FROM wa_menus WHERE product=?', ('heatmap_'+market,)).fetchone()
            group = {'stock':'Stocks','etf':'Funds','crypto':'Crypto'}[market]
            rows = conn.execute('''SELECT code,slug,name,logo,bars FROM wb_symbols WHERE code IN
                (SELECT title FROM home_items WHERE section='symbols' AND category=?) ORDER BY rowid''',(group,))
            instruments = []
            for row in rows:
                bars = json.loads(row['bars'])
                if len(bars)>1:
                    instruments.append(dict(code=row['code'], slug=row['slug'], name=row['name'], logo=row['logo'],
                                            prices=[bar[3] for bar in bars], volumes=[bar[4] for bar in bars]))
        return render_template('heatmap_page.html', market=market, instruments=instruments,
                               options=json.loads(options[0]), active_nav='products')

    @app.context_processor
    def wa_screen_context():
        if request.path.rstrip('/') != '/crypto-coins-screener':
            return {}
        with closing(get_conn()) as conn:
            row = conn.execute('SELECT config FROM saved_screens WHERE market=? AND name=?',
                               (session.get('reading_id','')+':Crypto',request.args.get('preset',''))).fetchone()
        return {'wa_coin_category':json.loads(row[0]).get('category','') if row else ''}

    @app.get('/dex-screener/')
    def wa_dex():
        with closing(get_conn()) as conn:
            options = conn.execute("SELECT choices FROM wa_menus WHERE product='dex_screener'").fetchone()
        return render_template('dex_screener_page.html', options=json.loads(options[0]), active_nav='products')

    def calendar_page():
        with closing(get_conn()) as conn:
            events = conn.execute('SELECT * FROM economic_events ORDER BY id').fetchall()
            events += conn.execute("SELECT *, 'USA' AS country FROM wa_us_events ORDER BY id").fetchall()
            guide = json.loads(conn.execute("SELECT blocks FROM publication_content WHERE post_id='calendar'").fetchone()[0])
        return render_template('economic_calendar_page.html', events=events, guide=guide, active_nav='products')

    def news_page(story=None):
        href = '/news/' + story.strip('/') + '/' if story else None
        section = request.args.get('section')
        with closing(get_conn()) as conn, conn:
            rows = conn.execute('SELECT * FROM wa_stories ORDER BY rowid').fetchall()
            groups = {}
            for row in rows:
                groups.setdefault(row['section'], []).append(row)
            article = None
            if href and story.strip('/') != 'top-stories/all':
                article = conn.execute('''SELECT * FROM home_items WHERE href=?
                      ORDER BY length(description) DESC LIMIT 1''', (href,)).fetchone()
                metadata = next((row for row in rows if row['href'] == href), None)
                if not article and not metadata:
                    metadata = conn.execute('''SELECT json_extract(headline.value,'$[0]') AS provider,
                        json_extract(headline.value,'$[1]') AS title, ? AS href
                        FROM wb_symbols, json_each(wb_symbols.meta,'$.headlines') AS headline
                        WHERE json_extract(headline.value,'$[2]')=? LIMIT 1''', (href, href)).fetchone()
                if not article and not metadata:
                    abort(404)
                if request.method == 'POST':
                    bookmark(conn, href)
                    return redirect(href, code=303)
                article = dict(article or metadata)
                if metadata:
                    article.update(dict(metadata))
                if story.startswith('DJN_DN20261217004334:'):
                    return render_template('dow_jones.html', article=article, active_nav='markets')
            saved = {row[0] for row in conn.execute('SELECT target FROM wa_bookmarks WHERE visitor=?', (visitor(),))}
            listing = None
            if story and not article:
                listing = 'Top stories'
            elif section == 'saved':
                listing = 'Saved'
                groups[listing] = list({row['href']:row for row in rows if row['href'] in saved}.values())
                known = {row['href'] for row in groups[listing]}
                for target in saved-known:
                    item = conn.execute('SELECT * FROM home_items WHERE href=?', (target,)).fetchone()
                    if item:
                        groups[listing].append(item)
            elif section in groups:
                listing = section
            elif section or request.args.get('market'):
                market = {'stocks-usa':'news1','cryptocurrencies':'news2','futures':'news3','currencies':'news4'}
                kind = market.get(request.args.get('market'), section)
                listing = {'news1':'US stocks','news2':'Crypto','news3':'Futures','news4':'Forex'}.get(kind,'Top stories')
                if kind in market.values():
                    groups[listing] = conn.execute('SELECT * FROM home_items WHERE section=? ORDER BY id', (kind,)).fetchall()
        return render_template('news_landing.html', article=article, groups=groups, listing=listing,
                               saved=saved, active_nav='markets')

    app.view_functions['news_landing'] = news_page
    app.view_functions['economic_calendar'] = calendar_page

    def macro_map_page():
        if request.args.get('map', 'Inflation Rate') != 'Inflation Rate':
            return other_maps()
        with closing(get_conn()) as conn:
            regions = conn.execute('SELECT * FROM wa_regions ORDER BY rowid').fetchall()
            observations = conn.execute('SELECT * FROM wa_inflation ORDER BY rowid').fetchall()
            flags = dict(conn.execute('SELECT code,image FROM wa_flags'))
            keys = {row[0]:json.loads(row[1]) for row in conn.execute(
                "SELECT product,choices FROM wa_menus WHERE product IN ('macro_limits','macro_dates')")}
        return render_template('macro_maps_inflation.html', regions=regions, observations=observations,
                               active_nav='products', flags=flags, **keys)

    def seller_offers(seller=None):
        with closing(get_conn()) as conn:
            rows = conn.execute('SELECT * FROM wa_offers WHERE ? IS NULL OR seller=? ORDER BY rowid',
                                (seller,seller)).fetchall()
        if not rows:
            abort(404)
        offers = [dict(row, previews=json.loads(row['previews'])) for row in rows]
        return render_template('scripts_marketplace.html', offers=offers, seller=seller, active_nav='community')

    app.add_url_rule('/scripts/marketplace/<seller>/', 'wa_seller', seller_offers)

    @app.before_request
    def wa_marketplace():
        if request.path.rstrip('/') == '/scripts/marketplace':
            return seller_offers()

    @app.context_processor
    def wa_archive_context():
        if request.path.rstrip('/') not in ('/scripts','/scripts/editors-picks') or any(
                request.args.get(key) for key in ('saved','open_source','type','sort')):
            return {}
        feed = 'scripts_editors-picks' if 'editors-picks' in request.path else 'scripts'
        start = max(1,request.args.get('page',1,type=int))
        with closing(get_conn()) as conn:
            pages = sorted({1} | {row[0] for row in conn.execute('''SELECT page FROM wc_script_positions
                WHERE feed=? UNION SELECT page FROM wa_script_archive WHERE feed=?''',(feed,feed))})
            if start not in pages:
                return {'archive_pages':pages,'archive_rows':[],'archive_start':start,'archive_end':start}
            end = min(pages[-1], start+max(0,request.args.get('more',0,type=int)))
            rows = []
            if start == 1:
                rows.extend(conn.execute('''SELECT p.* FROM wb_feed f JOIN wb_posts p ON f.post=p.id
                    WHERE f.feed=? ORDER BY position''',(feed.replace('-','_'),)))
            rows.extend(conn.execute('''SELECT p.* FROM wc_script_positions f JOIN wb_posts p ON f.post=p.id
                WHERE f.feed=? AND f.page BETWEEN ? AND ? ORDER BY f.page,f.position''',(feed,start,end)))
            rows.extend(conn.execute('''SELECT p.* FROM wa_script_archive f JOIN wb_posts p ON f.id=p.id
                WHERE f.feed=? AND f.page BETWEEN ? AND ? ORDER BY f.page,f.position''',(feed,start,end)))
            if not account():
                rows = [dict(row,boosted=0,saved=0,following=0) for row in rows if row['author']!='demo_trader']
        return {'archive_pages':pages,'archive_rows':rows,'archive_start':start,'archive_end':end}

    other_maps = app.view_functions.get('macro_maps')
    if other_maps:
        app.view_functions['macro_maps'] = macro_map_page

    @app.post('/api/wave2-a/profile/<name>')
    def wa_contact(name):
        username = account()
        if not username:
            abort(401)
        key = (username, name)
        with closing(get_conn()) as conn, conn:
            if not conn.execute('SELECT 1 FROM wa_authors WHERE name=?', (name,)).fetchone():
                abort(404)
            action = request.form.get('action')
            if action in ('follow', 'unfollow'):
                if action == 'follow':
                    conn.execute('INSERT OR IGNORE INTO wa_follows VALUES(?,?)', key)
                else:
                    conn.execute('DELETE FROM wa_follows WHERE username=? AND author=?', key)
                return jsonify(following=action == 'follow')
            body = request.form.get('body', '').strip()
            if action != 'message' or not 0 < len(body) <= 2000:
                abort(400)
            conn.execute('INSERT INTO wa_messages(username,author,body) VALUES(?,?,?)', (*key, body))
            return jsonify(body=body)

    @app.get('/u/<name>/')
    def wa_profile(name):
        with closing(get_conn()) as conn:
            profile = conn.execute('SELECT * FROM wa_authors WHERE name=?', (name,)).fetchone()
            if profile is None:
                connections = conn.execute('''SELECT n.author, n.kind, a.avatar FROM wa_network n
                    JOIN wa_authors a ON n.author=a.name WHERE n.username=?''', (name,)).fetchall()
                if not connections:
                    return render_template('u_person.html', name=name, connections=[], active_nav='')
                return render_template('u_person.html', name=name, connections=connections, active_nav='')
            posts = conn.execute('''SELECT p.*, m.duration, coalesce(l.locale,'en') AS locale,
                        (SELECT count(*) FROM wa_responses r WHERE r.publication=p.id) AS replies
                        FROM wa_publications p LEFT JOIN wa_media m ON m.href=p.href
                        LEFT JOIN wa_languages l ON l.publication=p.id
                        WHERE author=? ORDER BY p.id''', (profile['name'],)).fetchall()
            posts = [publication_state(conn, post) for post in posts]
            destinations = {row[0]:row[1] for row in conn.execute('''SELECT href,href FROM wb_posts
                WHERE href LIKE '/chart/%' UNION SELECT path || '/',path || '/' FROM wc_pages
                WHERE path LIKE '/script/%' ''')}
            for post in posts:
                post['canonical'] = destinations.get(post['href'])
            key = (account(), profile['name'])
            following = bool(conn.execute('SELECT 1 FROM wa_follows WHERE username=? AND author=?', key).fetchone())
            messages = conn.execute('SELECT body FROM wa_messages WHERE username=? AND author=? ORDER BY id', key).fetchall()
            people = conn.execute('''SELECT n.*, a.avatar, a.followers, a.ideas FROM wa_network n
                    LEFT JOIN wa_authors a ON a.name=n.username WHERE author=? ORDER BY n.rowid''',
                    (profile['name'],)).fetchall()
        return render_template('u_profile.html', profile=profile, posts=posts, people=people,
                               following=following, messages=messages, active_nav='')

    @app.get('/u/<name>/publication/<int:post_id>/')
    def wa_publication(name, post_id):
        with closing(get_conn()) as conn:
            post = conn.execute('SELECT * FROM wa_publications WHERE author=? AND id=?',
                                (name, post_id)).fetchone()
            if not post:
                abort(404)
            if conn.execute('SELECT 1 FROM wb_posts WHERE href=? AND family=?', (post['href'], 'ideas')).fetchone():
                return redirect(post['href'])
            post = publication_state(conn, post)
            post['saved'] = bool(conn.execute('SELECT 1 FROM wa_bookmarks WHERE visitor=? AND target=?',
                                             (visitor(), request.path.rstrip('/'))).fetchone())
            replies = conn.execute('SELECT body FROM wa_responses WHERE publication=? ORDER BY id DESC',
                                   (post_id,)).fetchall()
        return render_template('u_publication.html', post=post, replies=replies, active_nav='community')

    @app.post('/api/wave2-a/publications/<int:post_id>')
    def wa_react(post_id):
        action = request.form.get('action')
        if action in ('boost', 'comment') and not account():
            return jsonify(error='auth_required'), 401
        with closing(get_conn()) as conn, conn:
            if not conn.execute('SELECT 1 FROM wa_publications WHERE id=?', (post_id,)).fetchone():
                abort(404)
            if action == 'comment':
                body = request.form.get('body', '').strip()[:3000]
                if not body:
                    abort(400)
                conn.execute('INSERT INTO wa_responses(publication,body) VALUES(?,?)', (post_id, body))
            elif action == 'boost':
                key = (post_id, account())
                if not conn.execute('DELETE FROM wa_boosts WHERE publication=? AND username=?', key).rowcount:
                    conn.execute('INSERT INTO wa_boosts VALUES(?,?)', key)
            elif action == 'save':
                author = conn.execute('SELECT author FROM wa_publications WHERE id=?', (post_id,)).fetchone()[0]
                return jsonify(saved=bookmark(conn, f'/u/{author}/publication/{post_id}'))
            else:
                abort(400)
            post = publication_state(conn, conn.execute('SELECT * FROM wa_publications WHERE id=?', (post_id,)).fetchone())
            return jsonify(total=post['boosts']+post['boosted'], boosted=bool(post['boosted']))

    @app.get('/brokers/')
    def wa_brokers():
        with closing(get_conn()) as conn:
            brokers = conn.execute('SELECT * FROM wa_directory ORDER BY id').fetchall()
        return render_template('brokers_list.html', brokers=brokers, active_nav='brokers')

    @app.get('/brokers/<int:broker_id>/')
    def wa_broker_info(broker_id):
        with closing(get_conn()) as conn:
            broker = conn.execute('SELECT * FROM wa_directory WHERE id=?', (broker_id,)).fetchone()
            if broker is None:
                abort(404)
        return render_template('brokers_info.html', broker=broker, active_nav='brokers')
