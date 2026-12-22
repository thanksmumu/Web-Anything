import json
from contextlib import closing
from urllib.parse import urlsplit, urlencode
from flask import abort, request, render_template, jsonify, redirect
from werkzeug.exceptions import NotFound, MethodNotAllowed
from werkzeug.routing import BaseConverter
from db import load_site_config


class Region(BaseConverter):
    regex = r'[a-z]{2}(?:-[a-z]{2})?'


def install(app, get_conn):
    app.url_map.converters['region'] = Region
    cfg = load_site_config()
    handoffs = {path: name for key in ('footer_left','footer_right','legal','nav_items') for name,path in cfg[key]}
    handoffs.update({'/signin':'Sign in','/signup':'Sign up','/download':'Download the Uber Eats app','/ride':'Get a ride','/countries':'View all countries',
                     '/near-me/retail':'Retail & convenience','/facebook':'Facebook','/twitter':'Twitter',
                     '/instagram':'Instagram','/feed':'Find food','/checkout':'Checkout'})

    def destination(path):
        try:
            app.url_map.bind_to_environ(request.environ).match(urlsplit(path).path,method="GET")
            return path
        except (NotFound,MethodNotAllowed):
            return '/continue?' + urlencode({'to':path})

    @app.context_processor
    def ue_context():
        with closing(get_conn()) as conn:
            return {'prefs':conn.execute('SELECT * FROM preferences WHERE owner=guest()').fetchone(), 'destination':destination}

    @app.get('/')
    def landing():
        with closing(get_conn()) as conn:
            return render_template('index.html',home=True, invite=request.args.get('next') in ('/feed','/checkout','/favorites','/search'), promos=request.args.get('mod') in ('promos','savingDetails'),
                services=conn.execute('SELECT * FROM home_services').fetchall(),
                stores=conn.execute('SELECT * FROM home_stores').fetchall(),
                popular=conn.execute('SELECT * FROM home_links ORDER BY section,position').fetchall())

    @app.get('/api/addresses')
    def suggestions():
        with closing(get_conn()) as conn:
            return jsonify([row[0] for row in conn.execute('SELECT address FROM local_addresses WHERE owner=guest() AND instr(lower(address),lower(?))>0 LIMIT 5',(request.args.get('q','').strip(),))])

    @app.post('/api/preferences')
    def preferences():
        values=request.get_json()
        allowed={'mode':('Delivery','Pickup'),'savings':(0,1),'language':('English','Español','中文'),'promo':('DELIVERY','')}
        if not isinstance(values,dict) or not values: abort(400)
        with closing(get_conn()) as conn, conn:
            for key,value in values.items():
                if key=='address':
                    if not isinstance(value,str) or not 2<=len(value.strip())<=150:abort(400)
                    conn.execute('INSERT OR IGNORE INTO local_addresses VALUES(?,guest())',(value.strip(),))
                elif key not in allowed or value not in allowed[key]:abort(400)
                conn.execute(f'UPDATE preferences SET {key}=? WHERE owner=guest() AND id=1',(value,))
        return jsonify(ok=True,next=destination('/feed'))

    @app.get('/about')
    @app.get('/<region:country>/<region:language>', strict_slashes=False)
    @app.get('/<region:country>/<region:language>/about', strict_slashes=False)
    def localized_about(country=None,language=None):
        return render_template('about.html',about=True)

    @app.get('/<region:country>', strict_slashes=False)
    def region_home(country):
        return landing()

    @app.get('/<region:country>/account', strict_slashes=False)
    def region_account(country):
        return render_template('empty_destination.html',empty=True)

    @app.get('/<region:country>/about', strict_slashes=False)
    def about_boundary(country):
        return render_template('about.html',about=True)

    def store_return(target):
        if target in ('/feeds/FeaturedStoresSeeAllPlugin', '/pickup/near-me'):
            return target
        if not target or not target.startswith('/store/'):
            return None
        path = urlsplit(target).path.removesuffix('/start-group-order')
        with closing(get_conn()) as conn:
            shop = conn.execute('SELECT path FROM wa_shops WHERE path=?', (path,)).fetchone()
            return target if shop else None

    @app.get('/signin')
    @app.get('/signup')
    def guest_access():
        target=request.args.get('next')
        resume=('/?' + urlencode({'next':target})) if target in ('/checkout','/favorites','/search','/feed') else store_return(target) or '/'
        return render_template('guest_access.html',empty=True,resume=resume)

    @app.get('/deliver')
    @app.get('/gift-cards')
    def service_entry():
        return render_template('service_entry.html',empty=True)

    @app.get('/catalog-bottom-sheet')
    @app.get('/us-es/<path:localized>')
    @app.get('/account and protected account routes')
    @app.get('/account, /business, /checkout, /countries, /deliver, /favorites, /gift-cards, /help, /search')
    def empty_destination(localized=None):
        if localized in ('gift-cards','deliver'):
            return render_template('service_entry.html',empty=True)
        if localized and not localized.startswith(('account','catalog-bottom-sheet')):abort(404)
        return render_template('empty_destination.html',empty=True)

    @app.get('/invite',strict_slashes=False)
    def invite_entry():
        return redirect('/?next=%2Ffeed')

    @app.get('/login-redirect',strict_slashes=False)
    def login_entry():
        target = store_return(request.args.get('next'))
        if target:
            return redirect('/signin?' + urlencode({'next':target}))
        return redirect('/signin')

    @app.get('/s/signup',strict_slashes=False)
    @app.get('/<region:country>/<region:language>/s/signup',strict_slashes=False)
    def partner_registration(country=None,language=None):
        return redirect('/merchants/partner/us/en/s/signup')

    @app.get('/how-it-works/uber-eats-gift-card',strict_slashes=False)
    def gift_information():
        return redirect('/gift-cards')

    @app.get('/taco-bout-awkward')
    def taco_boundary():
        return render_template('arcade.html',kind='arcade')

    @app.get('/promo')
    def promo_entry():
        return redirect('/?mod=promos')

    @app.get('/terms/renewable-passes')
    def renewable_passes():
        with closing(get_conn()) as conn:
            return render_template('boundary.html',title='Uber One Terms and Conditions',path=request.path,
                                   terms=conn.execute('SELECT terms FROM wc_membership WHERE owner=guest()').fetchone()[0])

    @app.get('/brand/<slug>')
    @app.get('/brand-city/<city>/<slug>')
    def brand_boundary(slug,city=None):
        with closing(get_conn()) as conn:
            entry=conn.execute('SELECT title FROM home_links WHERE href=?',('/brand/'+slug,)).fetchone()
            if not entry:abort(404)
            art=conn.execute('SELECT * FROM landing_brands WHERE slug=?',(slug,)).fetchone()
            selected=conn.execute('SELECT city FROM brand_cities WHERE path=?',(request.path,)).fetchone()
            if city and not selected:abort(404)
            locations=conn.execute('SELECT city,path FROM brand_cities WHERE brand=? ORDER BY rowid',(slug,)).fetchall() if not city else []
            questions=conn.execute('SELECT questions FROM brand_questions WHERE brand=?',(slug,)).fetchone()
            return render_template('boundary.html',brand=True,title=entry[0],art=art,locations=locations,
                                   city=selected[0] if selected else '',questions=json.loads(questions[0]) if questions else [])

    @app.get('/continue')
    def handoff():
        path=request.args.get('to','/help') if request.path=='/continue' else request.path
        with closing(get_conn()) as conn:
            match=conn.execute('SELECT title,image,eta FROM home_stores WHERE href=? UNION ALL SELECT title,NULL,NULL FROM home_links WHERE href=?',(path,path)).fetchone()
            title=match['title'] if match else handoffs.get(path)
            if not title:abort(404)
            back=request.args.get('next','/')
            if not back.startswith(('/store/','/uber-one','/merchants/')) or '\\' in back:back='/'
            return render_template('boundary.html',title=title,match=match,path=path,back=back)

    for path in ('/help','/privacy','/privacy/choices','/terms','/pricing','/business','/download','/countries','/ride'):
        app.add_url_rule(path,view_func=handoff)

    @app.get('/orders')
    def history():
        with closing(get_conn()) as conn:
            return render_template('orders.html',orders=conn.execute('SELECT * FROM orders WHERE owner=guest() ORDER BY id DESC').fetchall())

    @app.post('/api/orders')
    def create_order():
        values=request.get_json()
        with closing(get_conn()) as conn,conn:
            prefs=conn.execute('SELECT * FROM preferences WHERE owner=guest()').fetchone()
            if values.get('reorder'):
                items=[dict(row) for row in conn.execute('SELECT * FROM reorder_items WHERE owner=guest()')]
                if not items:abort(400)
                values['store']=items[0]['store']
            else:items=values.get('items')
            if not items or not values.get('store') or not prefs['address']:abort(400)
            costs=[values.get(field,0) for field in ('fees','tip','discount')]
            if not all(type(cost)==int and 0<=cost<100000 for cost in costs):abort(400)
            order_id=conn.execute('INSERT INTO orders(store,address,status,fees,tip,discount,created,owner) VALUES(?,?,?,?,?,?,?,guest())',
                (values['store'],prefs['address'],'Preparing',*costs,cfg['baseline_clock'])).lastrowid
            for item in items:
                if not item.get('item') or not 1<=item.get('quantity',0)<=99 or not 0<=item.get('cents',-1)<100000:abort(400)
                conn.execute('INSERT INTO order_lines VALUES(?,?,?,?,?)',(order_id,item['item'],item['quantity'],item['cents'],item.get('instructions','')))
            conn.execute('DELETE FROM reorder_items WHERE owner=guest()')
            return jsonify(id=order_id,url=f'/orders/{order_id}'),201

    @app.route('/orders/<int:order_id>',methods=['GET','POST'])
    def receipt(order_id):
        with closing(get_conn()) as conn,conn:
            order=conn.execute('SELECT * FROM orders WHERE owner=guest() AND id=?',(order_id,)).fetchone()
            if not order:abort(404)
            if request.method=='POST':
                action=request.form.get('action')
                if action=='cancel' and order['status']=='Preparing':
                    conn.execute("UPDATE orders SET status='Canceled' WHERE id=?",(order_id,))
                elif action=='rate' and request.form.get('rating') in ('1','2','3','4','5') and order['status']!='Canceled':
                    conn.execute('UPDATE orders SET rating=?,review=? WHERE id=?',(request.form['rating'],request.form.get('review','')[:500],order_id))
                elif action=='reorder':
                    conn.execute('DELETE FROM reorder_items WHERE owner=guest()')
                    conn.execute('INSERT INTO reorder_items SELECT item,quantity,cents,instructions,?,guest() FROM order_lines WHERE order_id=?',(order['store'],order_id))
                else:abort(400)
                return redirect(request.path)
            lines=conn.execute('SELECT * FROM order_lines WHERE order_id=?',(order_id,)).fetchall()
            total=sum(line['quantity']*line['cents'] for line in lines)+order['fees']+order['tip']-order['discount']
            queued=conn.execute('SELECT 1 FROM reorder_items WHERE owner=guest() AND store=?',(order['store'],)).fetchone()
            delivery=conn.execute('SELECT * FROM delivery WHERE order_id=?',(order_id,)).fetchone()
            return render_template('orders.html',order=order,lines=lines,total=total,queued=queued,delivery=delivery)
