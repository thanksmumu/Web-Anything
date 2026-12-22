import json
import re
from contextlib import closing
from urllib.parse import quote, unquote

from flask import abort, jsonify, render_template, request, session


def products(conn, shop):
    rows = conn.execute('SELECT * FROM wa_products WHERE shop=? ORDER BY rowid', (shop,))
    return [dict(row, pictures=json.loads(row['gallery'])) for row in rows]


def cart(conn, shop):
    items = {item['id']: item for item in products(conn, shop)}
    lines = []
    for row in conn.execute('SELECT product,quantity,instructions FROM wa_cart WHERE owner=guest() AND shop=? ORDER BY rowid', (shop,)):
        item = items[row['product']]
        lines.append(dict(row, item=item['name'], cents=item['cents'], path=item['path'],
                          image=next(iter(item['pictures']), '')))
    return dict(lines=lines, count=sum(line['quantity'] for line in lines),
                total=sum(line['cents'] * line['quantity'] for line in lines))


def filter_items(items, category, query):
    if query:
        terms = [term.strip().lower() for term in re.split('[,\n]', query) if term.strip()]
        return [item for item in items if any(term in item['name'].lower() for term in terms)]
    if category == 'Deals':
        return [item for item in items if item['badge'] or item['original'] or item['shelf']=='Deals']
    selected = [item for item in items if item['shelf'] == category]
    if selected:
        return selected
    terms = {
        'Pasta, Rice & Grains': r'\b(pasta|spaghetti|macaroni|penne|linguine|quinoa|grains|rice)\b(?! krispies| pudding| cakes)',
        'Beauty': 'conditioner|shampoo|collagen|beauty|lotion|hair',
        'Snacks & Candy': 'chip|candy|cookie|snack|popcorn|chocolate|crackers|salsa|pound cake|cheesecake',
        'Beverages': 'milk|tea |soda|coffee|water|juice|lemonade|cola',
        'Dairy & Eggs': 'milk|cheese|cream|yogurt|egg|butter',
        'Frozen': 'frozen|ice cream|gelato|sorbet',
        'Electronics': 'apple watch|earbuds|wireless|usb|speaker|charger',
        'Produce': 'banana|apple |avocado|lettuce|onion|strawberr|tomato|lime',
        'Toys & Activities': 'lego|monopoly|toy|game',
        'Personal Care': 'tooth|hair|soap|skin|lotion|deodorant|shampoo|conditioner',
        'Household Essentials': 'detergent|paper|tissue|towel|trash|laundry',
    }
    pattern = terms.get(category) or '|'.join(re.escape(word.rstrip('s')) for word in category.split() if len(word)>2)
    return [item for item in items if pattern and re.search(pattern, item['name'], re.I)]


def install(app, get_conn):
    @app.get('/location')
    @app.get('/<country>/location')
    @app.get('/region/<slug>')
    def wa_location(slug=None, country=None):
        with closing(get_conn()) as conn:
            countries = conn.execute('SELECT * FROM countries ORDER BY rowid').fetchall()
            if country:
                entry = next((row for row in countries if row['path'].split('#')[0] == request.path), None)
                if not entry:
                    abort(404)
                return render_template('location_directory.html', countries=countries, country=entry, regions={})
            if request.args.get('section') == 'countries':
                return render_template('location_directory.html', countries=countries, regions={})
            selected = conn.execute('SELECT * FROM wa_cities WHERE path=?', (request.path if slug else request.args.get('place',''),)).fetchone()
            regions = {}
            for row in conn.execute('SELECT * FROM wa_cities ORDER BY rowid'):
                if selected and row['region'] != selected['region']:
                    continue
                if row['path'].startswith('/region/'):
                    current=row['path']
                    regions[current] = dict(name=row['region'],path=current,cities=[])
                elif regions:
                    regions[current]['cities'].append(row)
            return render_template('location_directory.html', regions=regions, selected=selected, countries=countries)

    @app.get('/store/<path:store_path>')
    def wa_store(store_path):
        parts = store_path.rstrip('/').split('/')
        with closing(get_conn()) as conn:
            selected=conn.execute('SELECT * FROM shopping_products WHERE path=?',('/product/b/'+request.args.get('product',''),)).fetchone()
            shops = conn.execute('SELECT * FROM wa_shops').fetchall()
            shop = next((row for row in shops if (len(parts)>1 and row['id']==parts[1]) or
                         unquote(row['path']).split('/')[2]==parts[0] or row['name'].lower().replace(' ','-').replace("'",'')==parts[0]), None)
            if not shop:
                if len(parts)>1:
                    store=conn.execute('''SELECT title, image, deal AS offer, eta AS details, kind, 'Stores near you' AS section
                                         FROM collections WHERE href LIKE ? LIMIT 1''',('%/'+parts[1],)).fetchone()
                    store = store or conn.execute('SELECT * FROM wc_stores WHERE path LIKE ? ORDER BY length(image) DESC LIMIT 1',('%/'+parts[1],)).fetchone()
                    if store:
                        return render_template('near_me_store.html', store=store,selected=selected)
                match = conn.execute('SELECT title,image,eta FROM home_stores WHERE href LIKE ?', ('/store/'+parts[0]+'/%',)).fetchone()
                if match:
                    return render_template('boundary.html', title=match['title'], match=match, path=request.path)
                abort(404)
            key = shop['id']
            restaurant = conn.execute("SELECT * FROM discovery WHERE shop=? AND category!='Grocery'",(key,)).fetchone()
            venue=conn.execute('SELECT * FROM restaurant_details WHERE shop=?',(key,)).fetchone()
            def load(table):
                scope = 'AND owner=guest()' if table in ('settings','favorites') else ''
                return conn.execute(f'SELECT * FROM wa_{table} WHERE shop=? {scope} ORDER BY rowid', (key,)).fetchall()
            shelves, departments = load('shelves'), load('departments')
            items = products(conn, key)
            detail = next((item for item in items if item['id']==parts[-1]), None)
            if selected:
                detail=next((item for item in items if item['id']==request.args['product'] or item['name'].casefold()==selected['name'].casefold()),None)
            if detail:
                row=conn.execute('SELECT facts FROM product_information WHERE id=?',(detail['id'],)).fetchone()
                detail['facts']=json.loads(row[0]) if row else {}
                if conn.execute('SELECT 1 FROM store_variants WHERE product=?', (detail['id'],)).fetchone():
                    detail['variants']=conn.execute('SELECT * FROM store_variants ORDER BY rowid').fetchall()
            query = request.args.get('q','').strip()[:350]
            category = request.args.get('category','')
            collection = request.args.get('scats') == parts[-1] and request.args.get('scatsectypes') == 'COLLECTION'
            storefront = shop['name']=='Gopuff' and not collection and parts[-1] in (
                '76e1983c-129e-4ec8-a12e-4fb2af0f8f93','1032982f-4b68-411d-946e-ce87015893d9')
            recovery = False
            if shop['name']=='Gopuff':
                departments = [dict(row) for row in departments]
                for dept in departments:
                    if dept['name']=='Pasta, Rice & Grains':
                        path=dept['path'].split('?')[0]
                        dept['path']=path+'?ps=1&scats='+path.rsplit('/',1)[1]+'&scatsectypes=COLLECTION&scatsubs='
            bare_target = shop['name']=='Target' and parts[-1] in ('4a5ff521-a7a4-4737-85a8-f676cfbadf30',
                'edc01859-94c7-4061-92a0-1a8fe802bc20',
                '786e6edc-52a3-5137-a91b-1a3404f7d2fd') and not request.args.get('scats') and not request.args.get('ps')
            if shop['name']=='Target' and (request.args.get('mod')=='storeInfo' or
                    (len(parts)==2 and not query and not category)):
                bare_target = True
            if len(parts)>2 and not detail and not category and not bare_target and not storefront:
                def matches(link):
                    return link.split('?')[0].endswith('/'+parts[-1])
                category = next((row['title'] for row in shelves if matches(row['path']) and
                                 request.args.get('scatsubs','') in row['path']), '')
                category = category or next((row['name'] for row in departments if matches(row['path'])), '')
            sections = [(row,[item for item in items if item['shelf']==row['title']]) for row in shelves]
            if bare_target:
                departments = conn.execute('''SELECT d.* FROM store_departments s JOIN wa_departments d
                    ON d.shop=s.shop AND trim(d.name)=s.name WHERE s.shop=? ORDER BY s.rowid''', (key,)).fetchall()
                stock = {item['id']:item for item in items}
                groups = {}
                for row in conn.execute('SELECT * FROM store_inventory WHERE shop=? ORDER BY rowid', (key,)):
                    groups.setdefault(row['shelf'], []).append(stock[row['product']])
                sections = [(dict(title=label,path=shop['path']+'?category='+quote(label)), group) for label,group in groups.items()]
            if shop['name']=='Gopuff':
                order={"Gifts they'll love":0,'Frozen':1,'Beverages':2}
                sections.sort(key=lambda section:order.get(section[0]['title'],3))
                for shelf, products_on_shelf in sections:
                    if shelf['title']=="Gifts they'll love":
                        priority=('Medicube Pdrn Pink Collagen','P.F. Candle Co. Classic','Laneige Lip Glowy Balm',
                                  'Sony Dualsense','Beats Solo Buds','P.F. Candle Co Teakwood')
                        products_on_shelf.sort(key=lambda item:next((rank for rank, prefix in enumerate(priority) if item['name'].startswith(prefix)),len(priority)))
            if shop['name']=='Target':
                for shelf, products_on_shelf in sections:
                    if shelf['title']=="Gifts for him":
                        priority=('JBL Go 5','NBA Los Angeles Lakers Youth','ASMODEE Catan',
                                  'NBA Los Angeles Lakers Two Tone','NFL Los Angeles Rams','Dealworthy')
                        products_on_shelf.sort(key=lambda item:next((rank for rank, prefix in enumerate(priority) if item['name'].startswith(prefix)),len(priority)))
            if shop['name']=='Dollar Tree':
                sections.sort(key=lambda section:section[0]['title']=='Christmas decor')
            if shop['name']=='MaiSon Flowers LA':
                flowers=('Purple Dream','Golden Sunshine','Sweetheart Rose Box','Lemon Glow','White Luxe','Signature Fuchsia')
                dates=('Petite Dates','Pistacio Drops','Blush Petite','Velvet collection','Royale Gourmet','The Royal Date Box','Dates & Nuts')
                def assortment(prefixes):
                    return [next(row for row in items if row['name'].startswith(prefix)) for prefix in prefixes
                            if any(row['name'].startswith(prefix) for row in items)]
                featured=assortment(flowers)
                dates_stock=assortment(dates)
                rose=next(row for row in shelves if row['title']=='Rose Bouquets')
                sections=[(dict(title='Rose Bouquets',path=rose['path']),featured),
                          (dict(title='Dates and Nuts',path=shop['path']+'?category=Dates+and+Nuts'),dates_stock),
                          (dict(title='Classic French House of Roses',path=rose['path']),[row for row in items if row['shelf']=='Rose Bouquets'])]+[
                             section for section in sections if section[0]['title']!='Rose Bouquets']
                departments=[]
            if not shop['fee'] and not departments and shop['name']!='MaiSon Flowers LA':
                departments = [dict(name=row['title'],path=row['path'],image='') for row in shelves]
            found = filter_items(items, category, query) if category or query else []
            if shop['name']=='MaiSon Flowers LA' and category=='Dates and Nuts' and not query:
                found=dates_stock
            sections = [(row,stock) for row,stock in sections if stock]
            if category and not query and not found and not recovery:
                recovery = collection
                if not collection:
                    category = ''
            results = list({item['id']:item for item in found}.values())
            return render_template('store_page.html', shop=shop, restaurant=restaurant, departments=departments, sections=sections,
                                   selected=selected,venue=venue,availability=bool(venue and not query and not category and request.args.get('mod') == 'quickView'),reviews=json.loads(venue['reviews']) if venue else [],
                                   offers=[] if bare_target else load('offers'), bare_target=bare_target,
                                   collection=collection, recovery=recovery, storefront=storefront, parent_path=quote(request.path.rsplit('/',1)[0]),
                                   settings=load('settings')[0], saved=bool(session.get('user', {}).get('signed_in') and load('favorites')),
                                   basket=cart(conn,key), product=detail, category=category, query=query, results=results,
                                   panel=request.args.get('mod',''), order=request.args.get('sort',''))

    @app.post('/api/store/<shop>/update')
    def wa_update(shop):
        values = request.get_json()
        if not isinstance(values,dict):
            abort(400)
        action = values.get('action')
        if action in ('add', 'set'):
            quantity = values.get('quantity', 1)
            minimum = 1 if action == 'add' else 0
            if type(quantity) is not int or not minimum <= quantity <= 99:
                abort(400)
            if not isinstance(values.get('product'), str):
                abort(400)
        elif action not in ('favorite', 'notice', 'list', 'scheduled', 'clear'):
            abort(400)
        with closing(get_conn()) as conn, conn:
            shop_row = conn.execute('SELECT path FROM wa_shops WHERE id=?',(shop,)).fetchone()
            if not shop_row:
                abort(404)
            if action == 'favorite':
                if not session.get('user', {}).get('signed_in'):
                    ret = values.get('return_path')
                    if not isinstance(ret, str) or not ret.startswith('/store/'):
                        ret = shop_row['path']
                    return jsonify(error='auth_required', signin='/signin?next=' + quote(ret, safe='')), 401
                if values.get('saved'):
                    conn.execute('INSERT OR IGNORE INTO wa_favorites VALUES (?,guest())',(shop,))
                else:
                    conn.execute('DELETE FROM wa_favorites WHERE shop=? AND owner=guest()',(shop,))
            elif action in ('notice','list','scheduled'):
                value = 0 if action=='notice' else str(values.get('value',''))[:350]
                conn.execute(f'UPDATE wa_settings SET {action}=? WHERE shop=? AND owner=guest()',(value,shop))
            elif action in ('add','set'):
                product = values.get('product')
                if not conn.execute('SELECT 1 FROM wa_products WHERE shop=? AND id=?',(shop,product)).fetchone():
                    abort(404)
                note = str(values.get('instructions',''))[:500]
                current = conn.execute('SELECT * FROM wa_cart WHERE owner=guest() AND shop=? AND product=? AND instructions=?',(shop,product,note)).fetchone()
                if current and action=='add':
                    quantity = min(99,current['quantity']+quantity)
                if quantity:
                    conn.execute('INSERT OR REPLACE INTO wa_cart VALUES (?,?,?,?,guest())',(shop,product,quantity,note))
                else:
                    conn.execute('DELETE FROM wa_cart WHERE owner=guest() AND shop=? AND product=? AND instructions=?',(shop,product,note))
                conn.execute('UPDATE wa_settings SET notice=0 WHERE owner=guest() AND shop=?',(shop,))
            elif action=='clear':
                conn.execute('DELETE FROM wa_cart WHERE owner=guest() AND shop=?',(shop,))
            else:
                abort(400)
            return jsonify(cart(conn,shop))
