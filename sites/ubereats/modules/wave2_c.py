import json
import re
from pathlib import Path
from urllib.parse import urlencode
from contextlib import closing

from flask import abort, redirect, render_template, request, url_for

PHOTO_WIDTHS = json.loads((Path(__file__).resolve().parents[1] / 'near-me-media.json').read_text())


def questions(conn, kind):
    return conn.execute('SELECT question,answer FROM wc_questions WHERE kind=? ORDER BY position', (kind,)).fetchall()


def has_catalog(conn):
    return bool(conn.execute("SELECT 1 FROM sqlite_master WHERE name='wa_shops'").fetchone())


def store_groups(conn, kind, query=''):
    rows = conn.execute('''SELECT * FROM wc_stores WHERE kind=? AND
        instr(lower(title || ' ' || details || ' ' || offer),lower(?)) ORDER BY position''', (kind, query))
    groups = {}
    for row in rows:
        groups.setdefault(row['section'], []).append(row)
    return [dict(name=name, stores=cards) for name, cards in groups.items()]


def find_products(conn, name):
    if not has_catalog(conn):
        return []
    words = [word.rstrip('s') for word in re.findall('[a-z]+', name.lower())
             if len(word) > 2 and word not in ('and', 'the', 'with', 'for', 'low', 'fat', 'reduced')]
    if not words:
        return []
    alternatives = {
        'Apparel & Accessories': {'shirt','sock','hoodie','sweater','beanie','glove','sunglasse','sweatshirt'},
        'Beverages & Drink Mixes': {'juice','cola','soda','milk','lemonade','tea','coffee','sparkling','drink'}
    }.get(name)
    matches = []
    seen = set()
    for product in conn.execute('''SELECT p.name,p.id,p.path,p.cents,p.gallery,s.name AS store
            FROM wa_products p JOIN wa_shops s ON p.shop=s.id ORDER BY p.rowid'''):
        if product['id'] in seen:
            continue
        tokens = set(word.rstrip('s') for word in re.findall('[a-z]+', product['name'].lower()))
        score = len(tokens.intersection(words))
        pictures = json.loads(product['gallery'])
        if pictures and (bool(tokens.intersection(alternatives)) if alternatives else set(words).issubset(tokens)):
            matches.append(dict(product, score=score, image=pictures[0]))
            seen.add(product['id'])
    return sorted(matches, key=lambda row: -row['score'])[:36]


def install(app, get_conn):
    def collection(conn, product=''):
        return conn.execute('''SELECT c.*, p.path AS available_path FROM collections c
            LEFT JOIN wa_shops s ON c.href LIKE '%/'||s.id
            LEFT JOIN wa_products p ON p.shop=s.id AND p.id=?
            WHERE c.kind='featured' ORDER BY available_path IS NULL, c.rowid''', (product,)).fetchall()

    @app.get('/eats-pass')
    def membership_entry():
        return redirect(url_for('wc_one', **request.args.to_dict()))

    @app.route('/uber-one', methods=['GET', 'POST'])
    def wc_one():
        with closing(get_conn()) as conn, conn:
            if request.method == 'POST':
                action = request.form.get('action')
                if action != 'cancel':
                    abort(400)
                conn.execute('UPDATE wc_membership SET active=0 WHERE owner=guest() AND id=1')
                return redirect(request.full_path, 303)
            member = conn.execute('SELECT * FROM wc_membership WHERE owner=guest() AND id=1').fetchone()
            back = request.args.get('next', '')
            store = conn.execute('SELECT path FROM wa_shops WHERE path=?', (back,)).fetchone() if back and has_catalog(conn) else None
            args = request.args.to_dict()
            for key in ('mod','modctx','ps'):
                args.pop(key,None)
            return render_template('uber_one_page.html', brand=True, member=member, review=request.args.get('mod')=='membershipCheckout',
                                   signed_out='cvs' in back.lower() or request.args.get('access-point')=='web_upsell_banner',
                                   offer=url_for('wc_one',**args), checkout=url_for('wc_one',mod='membershipCheckout',modctx='OFFER_SELECTION',ps=1,**args),
                                   questions=questions(conn, 'one'), back=store['path'] if store else '/near-me')

    @app.get('/shopping')
    @app.get('/shopping/<path:category>')
    def wc_shopping(category=None):
        with closing(get_conn()) as conn:
            if category:
                item = conn.execute('SELECT * FROM wc_directory WHERE path=?', (request.path,)).fetchone()
                if not item:
                    item = conn.execute('SELECT title AS name FROM home_links WHERE href=?',(request.path,)).fetchone()
                if not item:
                    item=conn.execute('SELECT name FROM shopping_tree WHERE path=?',(request.path,)).fetchone()
                if not item:
                    abort(404)
                parent='/shopping/1-low-fat-milk-2948' if category=='plain-1-low-fat-milk-2950' else request.path
                layout=conn.execute('SELECT structure FROM shopping_pages WHERE path=?',(parent,)).fetchone()
                if layout:
                    products=conn.execute('''SELECT p.* FROM shopping_inventory i JOIN shopping_products p ON p.path=i.product
                        WHERE category=? ORDER BY i.rowid''',(parent,)).fetchall()
                    if parent!=request.path:
                        flavored={row[0] for row in conn.execute('SELECT product FROM shopping_inventory WHERE category=?',('/shopping/flavored-1-low-fat-milk-2949',))}
                        products=[row for row in products if row['path'] not in flavored and not re.search('chocolate|strawberry|vanilla|flavored',row['name'],re.I)]
                else:
                    products=find_products(conn,item['name'])
                groups=conn.execute('SELECT groups_json FROM shopping_groups WHERE category=?',(parent,)).fetchone()
                return render_template('shopping_detail.html', category=item, products=products, catalog=json.loads(layout[0]) if layout else None,
                    stores=collection(conn), departments=json.loads(groups[0]) if groups else [])
            categories = conn.execute('SELECT * FROM wc_directory ORDER BY position').fetchall()
            return render_template('shopping_index.html', categories=categories)

    @app.get('/product/b/<item_id>')
    def shopping_product(item_id):
        with closing(get_conn()) as conn:
            product=conn.execute('SELECT * FROM shopping_products WHERE path=?',(request.path,)).fetchone()
            if not product:abort(404)
            page=conn.execute('''SELECT s.structure,i.category FROM shopping_inventory i JOIN shopping_pages s ON s.path=i.category
                               WHERE i.product=? LIMIT 1''',(request.path,)).fetchone()
            parent=page[1] if page else '/shopping'
            category=conn.execute('SELECT name FROM wc_directory WHERE path=?',(parent,)).fetchone()
            details=conn.execute('SELECT * FROM shopping_details WHERE path=?',(request.path,)).fetchone()
            images=json.loads(details['gallery']) if details else [product['image']]
            related=json.loads(details['related']) if details else []
            items=conn.execute('''SELECT p.* FROM shopping_inventory i JOIN shopping_products p ON p.path=i.product
                                  WHERE i.category=? AND p.path!=? ORDER BY i.rowid''',(parent,request.path)).fetchall()
            items.sort(key=lambda row:related.index(row['path']) if row['path'] in related else len(related))
            return render_template('shopping_product.html', selected=product, products=items[:12], stores=collection(conn,item_id),
                                   catalog=json.loads(page[0]) if page else {},parent=parent,parent_name=category[0] if category else '',
                                   details=details,images=images,availability=True)

    @app.get('/near-me/')
    @app.get('/near-me/<slug>')
    def related_category(slug=''):
        with closing(get_conn()) as conn:
            row=conn.execute('SELECT name FROM related_categories WHERE path=?',(request.path,)).fetchone()
            if not row:abort(404)
            return redirect('/search?' + urlencode({'q':row['name'].split(' near me')[0].replace(' Food','')}))

    @app.get('/feeds/<plugin>')
    @app.get('/deals')
    @app.get('/near-me')
    @app.get('/near-me/grocery')
    @app.get('/near-me/retail')
    def wc_near(plugin=None):
        kind = {'/near-me/grocery': 'grocery', '/near-me/retail': 'retail'}.get(request.path, 'food')
        with closing(get_conn()) as conn:
            if request.args.get('store'):
                selected = conn.execute('SELECT * FROM wc_stores WHERE kind=? AND path LIKE ?',
                    (request.args.get('kind', kind), '%/' + request.args['store'])).fetchone()
                if not selected:
                    abort(404)
                return render_template('near_me_store.html', store=selected)
            query = request.args.get('q', '').strip()[:100]
            places = conn.execute('SELECT * FROM wc_places ORDER BY rowid').fetchall() if kind == 'food' else []
            groups=store_groups(conn,kind,query)
            section=request.args.get('section')
            if section:groups=[group for group in groups if group['name']==section]
            paths=dict(conn.execute('SELECT title,path FROM feed_links'))
            if request.path=='/deals':
                section='Deals near you'
                groups=[dict(name=section,stores=conn.execute("SELECT * FROM wc_stores WHERE offer!='' GROUP BY path ORDER BY position").fetchall())]
            elif plugin=='FeaturedStoresSeeAllPlugin':
                stores=conn.execute('''SELECT c.*,f.shop IS NOT NULL AS saved FROM collections c
                    LEFT JOIN wa_favorites f ON f.shop=c.href AND f.owner=guest()
                    WHERE c.kind='local' ORDER BY c.rowid''').fetchall()
                return render_template('featured_stores.html',stores=stores,kind='local')
            elif plugin and not section:
                groups=[group for group in groups if paths.get(group['name'])==request.path]
                section=groups[0]['name'] if groups else 'Restaurants near me'
            for group in groups:
                group['url']=paths.get(group['name'],'/near-me')+'?'+urlencode({'section':group['name']})
            return render_template('near_me_index.html', brand=kind=='food' and request.path!='/deals', kind=kind, query=query, section=section,
                                   related=conn.execute('SELECT * FROM related_categories WHERE kind=? ORDER BY rowid',(kind,)).fetchall(),
                                   groups=groups, places=places, questions=questions(conn, kind),
                                   photo_widths=PHOTO_WIDTHS if request.path.startswith('/near-me') else {})

    @app.get('/feed')
    def wc_feed():
        with closing(get_conn()) as conn:
            prefs = conn.execute('SELECT * FROM preferences WHERE owner=guest() AND id=1').fetchone()
            if prefs['address'] and prefs['mode'] == 'Pickup':
                return redirect('/pickup/near-me')
            if prefs['address']:
                return redirect('/city/san-francisco-ca' if 'san francisco' in prefs['address'].lower() else '/search')
            return redirect('/?next=%2Ffeed')
