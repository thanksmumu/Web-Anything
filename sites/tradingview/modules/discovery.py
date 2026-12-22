import json
from contextlib import closing
from urllib.parse import urlencode
from flask import abort, redirect, render_template, request, session
import secrets


def install(app, get_conn):
    @app.route('/screener/',methods=['GET','POST'])
    @app.route('/crypto-screener/',methods=['GET','POST'])
    @app.route('/crypto-coins-screener/',methods=['GET','POST'])
    def instrument_screen():
        crypto = request.path.startswith('/crypto')
        visitor = session.setdefault('reading_id', secrets.token_hex(16))
        category = 'Crypto' if crypto else 'Stocks'
        market = visitor + ':' + category
        with closing(get_conn()) as conn, conn:
            saved = dict(conn.execute('SELECT name,config FROM saved_screens WHERE market=? ORDER BY name',(market,)))
            preset = request.values.get('preset','')[:60]
            config = json.loads(saved[preset]) if request.method=='GET' and preset in saved else request.values.to_dict()
            if request.method=='POST':
                if not preset.strip(): abort(400)
                if 'delete' in config:
                    conn.execute('DELETE FROM saved_screens WHERE market=? AND name=?',(market,preset))
                    return redirect(request.path)
                conn.execute('INSERT OR REPLACE INTO saved_screens VALUES(?,?,?)',(market,preset,json.dumps(config)))
                return redirect(request.path+'?'+urlencode({'preset':preset}))
            signed = bool((session.get('user') or {}).get('signed_in'))
            data = conn.execute('''SELECT DISTINCT w.code,w.name,w.logo,w.slug,CASE WHEN ? THEN w.watched ELSE 0 END AS watched,
                json_extract(w.bars,'$[#-1]') bar,json_extract(w.bars,'$[#-2][3]') prev
                FROM wb_symbols w JOIN home_items h ON h.title=w.code WHERE h.category=? AND h.section='symbols' ''',(signed,category)).fetchall()
            rows=[]
            financials = {} if crypto else dict(conn.execute('SELECT code, payload FROM screen_financials'))
            for item in data:
                opening,high,low,price,volume=json.loads(item['bar'])
                changes=round(100*(price/item['prev']-1),2)
                rows.append(dict(item,price=price,high=high,low=low,volume=volume,change=changes,open=opening,turnover=round(volume*price)))
                if item['code'] in financials:
                    rows[-1].update(json.loads(financials[item['code']]))
            return render_template('instrument_screen.html',crypto=crypto,rows=rows,config=config,saved=saved,preset=preset,active_nav='products')

    @app.get('/news/')
    @app.route('/news/<path:story>/', methods=['GET','POST'])
    def news_landing(story=None):
        with closing(get_conn()) as conn, conn:
            article=None
            if story:
                article=conn.execute('SELECT * FROM home_items WHERE href=?',('/news/'+story.strip('/')+'/',)).fetchone()
                if not article: abort(404)
                if request.method=='POST':
                    deleted=conn.execute('DELETE FROM news_saved WHERE href=?',(article['href'],))
                    if not deleted.rowcount: conn.execute('INSERT INTO news_saved VALUES(?)',(article['href'],))
                    return redirect(article['href'])
            saved={row[0] for row in conn.execute('SELECT href FROM news_saved')}
            market_tab={'stocks-usa':'news1','cryptocurrencies':'news2','futures':'news3','currencies':'news4'}.get(request.args.get('market'),'news0')
            tab=request.args.get('section',market_tab)
            rows=conn.execute("SELECT * FROM home_items WHERE category='News' AND (section=? OR (?='saved' AND href IN (SELECT href FROM news_saved))) GROUP BY href ORDER BY id",(tab,tab)).fetchall()
            return render_template('news_landing.html',article=article,items=rows,saved=saved,tab=tab,active_nav='markets')

    @app.get('/economic-calendar/')
    def economic_calendar():
        with closing(get_conn()) as conn:
            events=conn.execute('SELECT * FROM economic_events ORDER BY id').fetchall()
            guide=json.loads(conn.execute("SELECT blocks FROM publication_content WHERE post_id='calendar'").fetchone()[0])
        country_codes = {'us': 'USA', 'ca': 'Canada', 'eu': 'European Union', 'ru': 'Russia'}
        requested = request.args.get('countries', request.args.get('country', ''))
        selected = [country_codes.get(value.lower(), value) for value in requested.split(',') if value]
        countries = list(dict.fromkeys(event['country'] for event in events))
        if selected:
            events = [event for event in events if event['country'] in selected]
        return render_template('economic_calendar.html', events=events, guide=guide, active_nav='products',
                               countries=countries, selected=selected)

    @app.get('/pricing/')
    @app.get('/gopro/')
    def plans_boundary():
        with closing(get_conn()) as conn:
            plans=conn.execute('SELECT * FROM subscription_plans ORDER BY annual').fetchall()
        return render_template('plans_boundary.html',active_nav='products',pricing=True,dark_header=True,plans=plans)

    @app.get('/accounts/signin/')
    @app.get('/accounts/signup/')
    @app.get('/oauth/')
    def account_boundary():
        return render_template('account_boundary.html')

    @app.get('/privacy-policy/')
    @app.get('/policies/')
    @app.get('/terms-of-use/')
    def service_boundary():
        section=request.path.strip('/').split('/')[0]
        title={'pricing':'Plans and pricing','gopro':'Upgrade','privacy-policy':'Privacy Policy','policies':'Policies','terms-of-use':'Terms of Use','broker-awards':'Broker Awards'}.get(section,'Log in')
        return render_template('service_boundary.html',title=title,section=section)

    @app.get('/broker-awards/')
    def award_page():
        return render_template('award_page.html',active_nav='brokers')
