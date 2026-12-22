from contextlib import closing
from flask import render_template, request


def install(app, get_conn):
    from flask import redirect
    from db import load_site_config

    more = next(item for item in load_site_config()['nav_items'] if item['key'] == 'more')
    company = {entry['href']: entry['label'] for entry in more['links'] if entry['href'] in {
        '/about/', '/space-mission/', '/careers/', '/blog/en/', '/media-kit/', '/accessibility/'}}
    company.update({href: label for entry in more['links'] if entry['label'] == 'Downloads'
                    for label, href in entry['children']})

    def company_boundary():
        title = company[request.path.rstrip('/') + '/']
        return render_template('company_boundary.html', title=title, active_nav='more')

    for path in company:
        app.add_url_rule(path, 'company_boundary', company_boundary)

    @app.get('/support/solutions/43000614331/')
    def support_article_boundary():
        return redirect('/support/knowledge-base/')
    @app.get('/features/')
    @app.get('/social-network/')
    @app.get('/wall-of-love/')
    @app.get('/widget/')
    def product_intro():
        pages = {
            'features': ('Supercharged Supercharts', 'Charts that move markets', '/chart/', 'Supercharts'),
            'social-network': ('Trading, never alone', 'Join the social network of 100M+ globally-minded traders.', '/ideas/', 'Community ideas'),
            'wall-of-love': ('Love in every #TradingView', '100 million traders taking the future into their own hands.', '/ideas/editors-picks/', 'Editors’ picks'),
            'widget': ('Take our best parts for yourself', 'Copy and paste your way to a stunning financial UX with our free widgets.', '/chart/', 'Supercharts'),
        }
        heading, description, target, label = pages[request.path.strip('/')]
        return render_template('product_intro.html', heading=heading, description=description,
                               target=target, label=label, active_nav='products')

    @app.get('/support/knowledge-base/')
    def help_center():
        with closing(get_conn()) as conn:
            topics=conn.execute('SELECT * FROM help_topics ORDER BY rowid').fetchall()
        return render_template('help_center.html',topics=topics,active_nav='more')

    @app.get('/news-flow/')
    def news_flow():
        with closing(get_conn()) as conn:
            feed = request.args.get('feed')
            stories = conn.execute('''SELECT rowid AS story_id, * FROM wa_stories
                WHERE (? IS NULL OR section=?) AND rowid IN
                (SELECT min(rowid) FROM wa_stories WHERE (? IS NULL OR section=?) GROUP BY href)
                ORDER BY CASE WHEN ? IS NULL THEN coalesce((SELECT position FROM flow_order WHERE flow_order.href=wa_stories.href),999) ELSE 0 END, rowid LIMIT 100''', (feed, feed, feed, feed,feed)).fetchall()
            sections=conn.execute("SELECT DISTINCT section FROM wa_stories WHERE section!='Full feed'").fetchall()
            selected_id = request.args.get('story', type=int)
            selected = next((row for row in stories if row['story_id'] == selected_id), None)
            description = None
            if selected:
                description = conn.execute('''SELECT description FROM home_items WHERE href=?
                    AND description<>title ORDER BY length(description) DESC LIMIT 1''', (selected['href'],)).fetchone()
        return render_template('news_flow.html', stories=stories, sections=sections, selected=selected,
                               description=description, active_nav='products')

    @app.get('/macro-maps/')
    def macro_maps():
        with closing(get_conn()) as conn:
            data=conn.execute('SELECT * FROM economy_growth').fetchall()
        return render_template('macro_maps.html',countries=data,active_nav='products')

    @app.get('/portfolios/')
    def portfolios():
        return render_template('portfolios.html',active_nav='products')

    @app.get('/options/')
    @app.get('/options/chain/')
    def option_chain():
        return render_template('option_chain.html',active_nav='products')

    @app.get('/pine-screener/')
    def pine_screen():
        with closing(get_conn()) as conn:
            indicators=conn.execute("SELECT title,href FROM wb_posts WHERE family='scripts' AND kind='Indicator' ORDER BY picked DESC LIMIT 12").fetchall()
        return render_template('pine_screen.html',indicators=indicators,active_nav='products')

    @app.get('/the-leap/')
    @app.get('/the-leap/<slug>/')
    def leap(slug=None):
        import json
        from flask import abort
        with closing(get_conn()) as conn:
            contests = {key:json.loads(details) for key,details in conn.execute('SELECT slug,details FROM contest_archive ORDER BY rowid')}
        if slug and slug not in contests:
            abort(404)
        return render_template('leap.html',active_nav='community',contests=contests,slug=slug)

    @app.get('/trading/')
    def trading_space():
        return render_template('trading_space.html',active_nav='brokers',dark_header=True)
