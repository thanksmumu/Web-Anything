import re
from contextlib import closing
from datetime import datetime, timedelta

from flask import abort, g, jsonify, redirect, render_template, request
from markupsafe import Markup, escape
from db import load_site_config


def install(app, get_conn):
    clock = datetime.fromisoformat(load_site_config()['baseline_clock'])
    monday = clock - timedelta(days=14 + clock.weekday())

    @app.context_processor
    def shell():
        with closing(get_conn()) as conn:
            return dict(prefs=dict(conn.execute('SELECT * FROM home_preferences')),
                        saved_links=conn.execute('SELECT * FROM home_bookmarks ORDER BY rowid DESC').fetchall(),
                        search_tags=conn.execute('SELECT * FROM home_tags').fetchall())

    @app.template_filter('step_links')
    def step_links(value):
        return Markup(re.sub(r'\[([^\]]+)\]\((/[\w/-]+)\)', r'<a href="\2">\1</a>', str(escape(value))))

    @app.get('/')
    def home():
        with closing(get_conn()) as conn:
            sections = {key: conn.execute(f'SELECT * FROM home_{key} ORDER BY rowid').fetchall()
                        for key in ('focus','stats','steps','challenges','pulse','news')}
        days = [(monday + timedelta(days=index)).strftime('%a %b %d %Y') for index in range(21)]
        return render_template('index.html', active_nav='home', days=days, **sections)

    @app.get('/api/home/search')
    def home_search():
        term = request.args.get('q','').strip()[:140]
        with closing(get_conn()) as conn:
            rows = conn.execute('''SELECT title,href FROM home_catalog WHERE instr(lower(title || ' ' || href), lower(?))
                                   OR href IN (SELECT path FROM code_books WHERE instr(lower(meta),lower(?)))
                                   OR href IN (SELECT href FROM wb_catalog WHERE instr(lower(details),lower(?)))
                                   ORDER BY instr(lower(title), lower(?))=0,length(title),rowid LIMIT 30''',(term,term,term,term))
            return jsonify([dict(row) for row in rows if not g.guest or '/demo_kaggler/' not in row['href']])

    @app.post('/api/home/preferences')
    def home_preferences():
        payload = request.get_json()
        if not isinstance(payload.get('value'),bool):
            abort(400)
        with closing(get_conn()) as conn, conn:
            if not conn.execute('UPDATE home_preferences SET value=? WHERE name=?',
                                (payload['value'],payload.get('name'))).rowcount:
                abort(400)
        return jsonify(ok=True)

    @app.post('/api/home/focus')
    def home_focus():
        selected = request.form.get('choice',type=int)
        with closing(get_conn()) as conn, conn:
            card = conn.execute('SELECT href FROM home_focus WHERE id=?',(selected,)).fetchone()
            if not card:
                abort(400)
            conn.execute('INSERT OR REPLACE INTO home_preferences VALUES(?,?)',('choice',selected))
            conn.execute("UPDATE home_preferences SET value=0 WHERE name='focus'")
        return redirect(card['href'],code=303)

    @app.post('/api/home/bookmarks')
    def home_bookmark():
        href = request.get_json().get('href')
        with closing(get_conn()) as conn, conn:
            if conn.execute('DELETE FROM home_bookmarks WHERE href=?',(href,)).rowcount:
                return jsonify(saved=False)
            if not conn.execute('INSERT INTO home_bookmarks SELECT href,title,host FROM home_challenges WHERE href=?',(href,)).rowcount:
                abort(404)
        return jsonify(saved=True)
