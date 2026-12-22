from contextlib import closing
from flask import abort, redirect, render_template, request, session
from db import load_site_config


def install(app, get_conn):
    @app.get('/city/<slug>')
    @app.get('/find-near-me/<slug>/food')
    @app.get('/category/<slug>')
    @app.get('/search')
    @app.get('/favorites')
    def discovery(slug=''):
        with closing(get_conn()) as conn:
            city = conn.execute('SELECT name FROM wa_cities WHERE path=?',(request.path,)).fetchone()
            if request.path.startswith('/find-near-me/'):
                city = conn.execute("SELECT replace(name,' Food Near Me','') AS name FROM wc_places WHERE path=?",(request.path,)).fetchone()
                if not city:abort(404)
            favorites = request.path == '/favorites'
            query = (request.args.get('q') or request.args.get('keyword') or '').strip()[:150]
            category = request.args.get('cuisine',slug.replace('-',' ') if request.path.startswith('/category/') else '')
            categories = [row[0] for row in conn.execute('SELECT DISTINCT category FROM discovery')]
            sort = {'rating':'rating DESC','time':'minutes','fee':'fee','price':'price'}.get(request.args.get('sort'),'discovery.rowid')
            rows = conn.execute('''SELECT discovery.*,wa_shops.name,wa_shops.path FROM discovery JOIN wa_shops ON id=shop
                WHERE instr(lower(name||' '||keywords||' '||category),lower(?)) AND instr(lower(category||' '||keywords),lower(?))
                AND price=coalesce(?,price) AND discovery.rating>=? AND discovery.fee<=? AND eligible>=?
                AND (NOT ? OR shop IN (SELECT shop FROM wa_favorites WHERE owner=guest())) ORDER BY ''' + ('discovery.' + sort if '.' not in sort else sort),
                (query,category,request.args.get('price',type=int),request.args.get('rating',0,type=float),request.args.get('fee',9999,type=int),int(bool(request.args.get('one'))),favorites)).fetchall()
            if favorites:
                rows.extend(conn.execute('''SELECT c.title AS name,c.href AS path,'/static/wave2_c/'||c.image AS image,
                    CASE c.kind WHEN 'pickup' THEN 'Pickup' ELSE 'Delivery' END AS category,c.rating,CAST(c.eta AS INTEGER) AS minutes,0 AS fee,0 AS eligible,1 AS price
                    FROM collections c JOIN wa_favorites f ON f.shop=c.href AND f.owner=guest()
                    WHERE c.kind IN ('pickup','local') AND instr(lower(c.title),lower(?)) ORDER BY f.rowid''',(query,)).fetchall())
            links = conn.execute('SELECT * FROM home_links WHERE instr(lower(title),lower(?))',(query,)).fetchall() if query and not favorites else []
            products = conn.execute('SELECT DISTINCT name,path FROM wa_products WHERE instr(lower(name),lower(?)) LIMIT 24',(query,)).fetchall() if query and not favorites else []
            return render_template('discover.html',stores=rows,query=query,city=city,category=category,categories=categories,favorites=favorites,links=links,products=products)

    @app.route('/account',methods=['GET','POST'])
    def account():
        if not session.get('user',{}).get('signed_in'):
            if request.method=='POST':abort(403)
            return render_template('empty_destination.html',empty=True)
        if request.method=='POST' and 'logout' in request.form:
            session.clear()
            return redirect('/account',303)
        with closing(get_conn()) as conn, conn:
            if request.method=='POST':
                address=request.form.get('address','').strip()[:150]
                if address:
                    conn.execute('UPDATE profile SET address=? WHERE owner=guest()',(address,))
                    conn.execute('UPDATE preferences SET address=? WHERE owner=guest()',(address,))
                    conn.execute('INSERT OR IGNORE INTO local_addresses VALUES(?,guest())',(address,))
                if 'method' in request.form and conn.execute('SELECT 1 FROM wallet WHERE owner=guest() AND method=?',(request.form['method'],)).fetchone():
                    conn.execute('UPDATE wallet SET selected=(method=?) WHERE owner=guest()',(request.form['method'],))
                if 'membership' in request.form:
                    conn.execute('UPDATE wc_membership SET active=1-active WHERE owner=guest()')
                return redirect('/account',303)
            return render_template('account.html',profile=conn.execute('SELECT * FROM profile WHERE owner=guest()').fetchone(),methods=conn.execute('SELECT * FROM wallet WHERE owner=guest()').fetchall(),member=conn.execute('SELECT active FROM wc_membership WHERE owner=guest()').fetchone()[0])

    @app.route('/checkout',methods=['GET','POST'])
    def checkout():
        with closing(get_conn()) as conn,conn:
            shops=conn.execute('SELECT DISTINCT id,name,path FROM wa_shops JOIN wa_cart ON shop=id AND owner=guest()').fetchall()
            shop=next((row for row in shops if row['id']==request.args.get('shop')),next(iter(shops),None))
            if not shop:
                return render_template('checkout.html')
            lines=conn.execute('''SELECT DISTINCT product,name,cents,quantity,instructions FROM wa_cart JOIN wa_products
                ON product=id AND wa_cart.shop=wa_products.shop WHERE owner=guest() AND wa_cart.shop=?''',(shop['id'],)).fetchall()
            prefs=conn.execute('SELECT * FROM preferences WHERE owner=guest()').fetchone()
            member=conn.execute('SELECT active FROM wc_membership WHERE owner=guest()').fetchone()[0]
            method=conn.execute('SELECT method FROM wallet WHERE owner=guest() AND selected').fetchone()[0]
            info=conn.execute('SELECT * FROM discovery WHERE shop=?',(shop['id'],)).fetchone()
            subtotal=sum(row['cents']*row['quantity'] for row in lines)
            fee=0 if prefs['mode']=='Pickup' else info['fee'] if info else 655
            promo=request.form.get('promo',prefs['promo']).strip().upper()
            error='This promo code is not valid.' if promo not in ('','DELIVERY') else ''
            discount=fee if promo=='DELIVERY' or member and info and info['eligible'] else 0
            tip=request.form.get('tip',0,type=int)
            if tip not in (0,10,15,20):abort(400)
            gratuity=(subtotal*tip+50)//100
            address=request.form.get('address',prefs['address'] or conn.execute('SELECT address FROM profile WHERE owner=guest()').fetchone()[0]).strip()[:150]
            if request.method=='POST' and not error:
                conn.execute('UPDATE preferences SET address=?,promo=? WHERE owner=guest()',(address,promo))
                if request.form.get('action')=='place' and address:
                    order=conn.execute("INSERT INTO orders(store,address,status,fees,tip,discount,created,owner) VALUES(?,?,'Preparing',?,?,?,?,guest())",(shop['name'],address,fee,gratuity,discount,load_site_config()['baseline_clock'])).lastrowid
                    conn.executemany('INSERT INTO order_lines VALUES(?,?,?,?,?)',[(order,row['name'],row['quantity'],row['cents'],row['instructions']) for row in lines])
                    conn.execute('INSERT INTO delivery VALUES(?,?,?,?)',(order,request.form.get('instructions','')[:250],method,prefs['mode']))
                    conn.execute('DELETE FROM wa_cart WHERE owner=guest() AND shop=?',(shop['id'],))
                    return redirect(f'/orders/{order}',303)
            return render_template('checkout.html',shop=shop,shops=shops,lines=lines,subtotal=subtotal,fee=fee,discount=discount,tip=tip,method=method,address=address,error=error,promo=promo,gratuity=gratuity)
