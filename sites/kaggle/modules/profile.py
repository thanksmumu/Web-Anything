import json
from contextlib import closing

from flask import abort, redirect, render_template, request, session

from db import load_site_config


def install(app, get_conn):
    config = load_site_config()
    profile = '/' + config['default_auth']['handle']

    @app.route('/settings',methods=['GET','POST'])
    def settings():
        tab = {'notifications':'Notifications','api':'API Tokens','api-tokens':'API Tokens'}.get(request.args.get('tab'), 'Account')
        if tab == 'API Tokens':
            if request.method != 'GET':
                abort(405)
            return render_template('account.html', title='Settings', tab=tab)
        name = 'Theme' if tab == 'Account' else tab
        choices = ('System','Light','Dark') if name == 'Theme' else ('On','Off')
        with closing(get_conn()) as conn, conn:
            if request.method == 'POST':
                value = request.form.get('value')
                if value not in choices:
                    abort(400)
                conn.execute('UPDATE account_preferences SET value=? WHERE name=?',(value,name))
                return redirect(request.full_path.rstrip('?'),303)
            preference = conn.execute('SELECT value FROM account_preferences WHERE name=?',(name,)).fetchone()
            value = preference[0] if preference else None
        return render_template('account.html',title='Settings',tab=tab,name=name,value=value,choices=choices)

    @app.post('/settings/delete-account')
    def remove_account():
        if request.form.get('confirm') != 'delete':
            abort(400)
        with closing(get_conn()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO account_preferences VALUES ('Account','Deleted')")
            conn.execute('UPDATE wc_access SET signed_in=0')
            conn.execute('UPDATE wb_notebook_access SET signed_in=0')
        session.clear()
        return redirect('/account/login', 303)

    @app.get('/cookies')
    @app.get('/learn-guides')
    @app.get('/learn-course-certificates')
    def public_guide():
        with closing(get_conn()) as conn:
            article = conn.execute('SELECT * FROM public_guides WHERE path=?',(request.path,)).fetchone()
        return render_template('account.html',title=article['title'],article=article)

    @app.get('/learn/overview', endpoint='learn_home_alias')
    def learn_home_alias():
        return redirect('/learn')

    @app.get('/alexisbcook/titanic-tutorial')
    def titanic_notebook_alias():
        return redirect('/code/alexisbcook/titanic-tutorial')

    @app.get('/docs/notebooks')
    def notebook_docs():
        return render_template('code_info.html',active_nav='code')

    @app.get(profile)
    @app.get(profile + '/<tab>')
    def user_profile(tab='about'):
        tabs = ('About','Competitions','Datasets','Code','Discussion','Activity','Followers','Following')
        if tab not in [label.lower() for label in tabs]:
            abort(404)
        with closing(get_conn()) as conn:
            records = conn.execute('''
                SELECT kind, title, href FROM wb_catalog WHERE created=1 OR href IN
                    (SELECT href FROM competition_entries UNION SELECT parent FROM wb_submissions)
                UNION ALL SELECT 'code',title,path FROM code_books WHERE category='Your Work'
                UNION ALL SELECT 'discussion',title,'/discussions/'||forum||'/'||id FROM wc_topics
                    WHERE mine=1 OR EXISTS (SELECT 1 FROM wc_replies WHERE topic=wc_topics.id)
                UNION ALL SELECT 'discussion',title,href FROM wb_topics WHERE author='Jordan Chen'
                UNION ALL SELECT 'courses',title,path FROM learn_courses WHERE started=1
                UNION ALL SELECT 'bookmarks',title,href FROM home_bookmarks
            ''').fetchall()
            totals = dict(conn.execute('SELECT title,total FROM home_stats'))
        groups = {name.lower():[row for row in records if row['kind']==name.lower()] for name in tabs}
        return render_template('profile.html',tabs=tabs,tab=tab,groups=groups,totals=totals,
                               entries=records if tab in ('about','activity') else groups[tab])

    services = {path:name for name,path in config['more'] if path not in ('/progression','/rankings')}
    services.update({'/enterprise':'Enterprise','/account/login':'Sign In','/oauth/google':'Sign in with Google',
                     '/account/login/google':'Sign in with Google','/account/register':'Register',
                     '/blog/introducing-the-benchmarks-resource-grant-program':'Benchmark Research Grants'})

    def external_service():
        with closing(get_conn()) as conn:
            if request.path in ('/blog','/blog/'):
                posts=conn.execute('SELECT * FROM editorial_posts ORDER BY position').fetchall()
                return render_template('editorial.html',posts=posts)
            article=conn.execute('SELECT * FROM public_pages WHERE path=?',(request.path,)).fetchone()
            if article:
                team=conn.execute('SELECT * FROM public_team ORDER BY position').fetchall() if request.path=='/about/team' else []
                return render_template('public_page.html',title=article['title'],content=json.loads(article['content']),team=team)
        return render_template('boundary.html',title=services[request.path])

    for path in services:
        app.add_url_rule(path,view_func=external_service)

    app.add_url_rule('/blog/',view_func=external_service)

    @app.get('/blog/<slug>/')
    def editorial_detail(slug):
        with closing(get_conn()) as conn:
            post=conn.execute('SELECT * FROM editorial_posts WHERE path=?',(request.path,)).fetchone()
        if not post:
            abort(404)
        return render_template('editorial.html',post=post)

    @app.get('/rankings')
    @app.get('/rankings/<section>')
    def rankings(section='competitions'):
        with closing(get_conn()) as conn:
            sections={'competitions':'Competition','datasets':'Dataset','code':'Code','grandmasters':'Grandmasters','awards':'Awards'}
            category = request.args.get('category',sections.get(section))
            categories = [row[0] for row in conn.execute('SELECT category FROM rankings GROUP BY category ORDER BY min(rowid)')]
            categories.extend(['Grandmasters','Awards'])
            if category not in categories:
                abort(404)
            ranking=category if category not in ('Grandmasters','Awards') else 'Competition'
            records = conn.execute('SELECT r.*,p.portrait,p.city,p.organization FROM rankings r LEFT JOIN ranking_people p USING(username) WHERE category=? ORDER BY rank',(ranking,)).fetchall()
            art=dict(conn.execute('SELECT name,asset FROM ranking_art'))
            if category=='Awards':
                records=sorted(records,key=lambda row: int(row['medals'].splitlines()[0] or 0) if row['medals'] else 0,reverse=True)
        return render_template('rankings.html',title='Rankings',category=category,sections=sections,records=records,art=art)

    @app.get('/docs/<path:section>')
    def documentation(section):
        return render_template('boundary.html',title='Documentation · '+section.replace('-', ' ').title())
