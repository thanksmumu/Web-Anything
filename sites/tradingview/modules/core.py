from collections import defaultdict
import secrets
from contextlib import closing
from urllib.parse import urlsplit, urlencode

from flask import abort, jsonify, render_template, request, session
from werkzeug.exceptions import NotFound, MethodNotAllowed
from werkzeug.routing import RequestRedirect


def install(app, get_conn):
    def preference_owner():
        return session.setdefault('reading_id', secrets.token_hex(16))

    from pathlib import Path
    import json
    footer_groups=json.loads((Path(app.root_path)/'seeds/footer.json').read_text())
    @app.context_processor
    def shell_context():
        adapter = app.url_map.bind_to_environ(request.environ)

        def destination(href, label='', item_id=None):
            parsed = urlsplit(href)
            if parsed.netloc or not parsed.path.startswith('/'):
                return '/?' + urlencode({'panel': label})
            try:
                adapter.match(parsed.path, method='GET')
                return href
            except RequestRedirect as redirect:
                return urlsplit(redirect.new_url).path + ('?' + parsed.query if parsed.query else '')
            except (NotFound, MethodNotAllowed):
                if item_id:
                    return '/?preview=' + str(item_id)
                return '/?' + urlencode({'panel': label, 'path': parsed.path})

        with closing(get_conn()) as conn:
            prefs = dict(conn.execute('SELECT name, value FROM home_preferences'))
            prefs.update(conn.execute('SELECT name,value FROM visitor_preferences WHERE visitor=?', (preference_owner(),)))
        return {'destination': destination, 'shell_prefs': prefs, 'footer_groups':footer_groups}

    @app.get('/')
    @app.get('/search')
    def home():
        sections = defaultdict(list)
        query = request.args.get('keyword', request.args.get('q','')).strip()[:200]
        matches = []
        with closing(get_conn()) as conn:
            if query:
                matches = conn.execute('SELECT * FROM home_items WHERE title LIKE ? OR description LIKE ? ORDER BY lower(title)=lower(?) DESC, id LIMIT 60', ('%'+query+'%', '%'+query+'%', query)).fetchall()
            for row in conn.execute('SELECT * FROM home_items ORDER BY id'):
                sections[row['section']].append(row)
            preview = conn.execute('SELECT * FROM home_items WHERE id=?',
                                   (request.args.get('preview'),)).fetchone()
        if not (session.get('user') or {}).get('signed_in'):
            for group in sections:
                sections[group] = [dict(row, boosted=0) for row in sections[group]]
            matches = [dict(row, boosted=0) for row in matches]
            if preview:
                preview = dict(preview, boosted=0)
        return render_template('index.html', sections=sections, preview=preview, matches=matches,
                               panel=request.args.get('panel',''), search_value=query,
                               show_search=request.path.startswith('/search'), active_nav='home')

    @app.get('/api/home/search')
    def search_home():
        query = request.args.get('q','').strip()[:200]
        tab = request.args.get('tab','Symbols')
        category = request.args.get('category','All')
        where = ['(title LIKE ? OR description LIKE ? OR author LIKE ?)']
        params = ['%' + query + '%'] * 3
        if tab == 'Symbols':
            where.append("section='symbols'")
            if category == 'More':
                where.append("category NOT IN ('Stocks','Funds','Futures','Forex','Crypto','Indices','Bonds','Economy','Options')")
            elif category != 'All':
                where.append('category=?')
                params.append(category)
        elif tab == 'People':
            where.append("profile != ''")
        else:
            where.append('category=?')
            params.append(tab)
        sql = 'SELECT * FROM home_items WHERE ' + ' AND '.join(where)
        if tab == 'People':
            sql += ' GROUP BY profile'
        sql += ' ORDER BY lower(title)=lower(?) DESC, title LIKE ? DESC, id LIMIT 60'
        if not query and tab=='Symbols' and category=='All':
            sql=sql.replace('ORDER BY lower(title)',"ORDER BY CASE title WHEN 'XAUUSD' THEN 0 WHEN 'MNQ' THEN 1 WHEN 'NQ' THEN 2 WHEN 'SPY' THEN 3 WHEN 'NVDA' THEN 4 WHEN 'ES' THEN 5 WHEN 'QQQ' THEN 6 WHEN 'BTCUSD' THEN 7 WHEN 'BTCUSDT' THEN 8 ELSE 9 END, lower(title)")
        with closing(get_conn()) as conn:
            results = [dict(row) for row in conn.execute(sql, params + [query, query+'%'])]
        resolve = shell_context()['destination']
        signed = bool((session.get('user') or {}).get('signed_in'))
        for item in results:
            if not signed:
                item['boosted'] = 0
            if tab == 'People':
                item.update(title=item['author'].removeprefix('by '), description='', image='')
                item['href'] = resolve(item['profile'], item['title'])
            else:
                item['href'] = resolve(item['href'], item['title'], item['id'])
        return jsonify(results)

    @app.post('/api/home/boost/<int:item_id>')
    def home_boost(item_id):
        if not (session.get('user') or {}).get('signed_in'):
            return jsonify(error='auth_required'), 401
        with closing(get_conn()) as conn, conn:
            changed = conn.execute("UPDATE home_items SET boosted=1-boosted WHERE id=? AND category IN ('Ideas','Scripts')", (item_id,))
            if not changed.rowcount:
                abort(404)
            row = conn.execute('SELECT boosts+boosted AS total, boosted FROM home_items WHERE id=?', (item_id,)).fetchone()
            conn.execute('''UPDATE wb_posts SET boosted=(SELECT boosted FROM home_items WHERE id=?)
                          WHERE source_href=(SELECT href FROM home_items WHERE id=?)''',(item_id,item_id))
            conn.execute('''UPDATE wc_pages SET boosted=? WHERE substr(slug,1,8) IN
                         (SELECT id FROM wb_posts WHERE family='scripts' AND source_href=(SELECT href FROM home_items WHERE id=?))''',
                         (row['boosted'],item_id))
            return jsonify(dict(row))

    @app.post('/api/home/preferences')
    def preferences():
        name, value = request.form.get('name'), request.form.get('value', '')
        if not ((name == 'language' and value.isalpha() and len(value)<=5) or
                (name == 'theme' and value in ('light','dark'))):
            abort(400)
        with closing(get_conn()) as conn, conn:
            conn.execute('INSERT OR REPLACE INTO visitor_preferences(visitor,name,value) VALUES(?,?,?)', (preference_owner(),name,value))
        return jsonify(ok=True)
