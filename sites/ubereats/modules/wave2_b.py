import json
from contextlib import closing
from urllib.parse import quote

from flask import abort, redirect, render_template, request, session, jsonify


def install(app, get_conn):
    public_boundaries = {
        '/merchants/us/en/' + path for path in (
            'academy', 'academy/storefront', 'academy/tools', 'pricing',
            'resources/success-stories', 's/signup')
    } | {'/merchants/manager/public/change-of-ownership/store-selection'}

    def merchant_boundary():
        return render_template('merchant_boundary.html', empty=True)

    @app.template_filter('partner_link')
    def partner_link(path):
        if path.split('#', 1)[0] in public_boundaries:
            return path.replace('/merchants/', '/merchants/partner/', 1)
        return path

    def field(key, required=True):
        value = request.form.get(key, '').strip()
        if (required and not value) or len(value) > 250:
            abort(400)
        return value

    @app.get('/meal-plan/create/new')
    @app.route('/meal-plan', methods=['GET', 'POST'], strict_slashes=False)
    def meal_plan():
        with closing(get_conn()) as conn, conn:
            if request.method == 'POST':
                if 'remove' in request.form:
                    conn.execute('DELETE FROM meal_plans WHERE owner=guest() AND id=?', (field('remove'),))
                else:
                    conn.execute('INSERT INTO meal_plans(name,address,guests,owner) VALUES (?,?,?,guest())',
                                 (field('name'), field('address'), field('guests', False)))
                return redirect('/meal-plan', 303)
            return render_template('meal_plan_home.html', create=request.path.endswith('/create/new') or request.args.get('create') == 'new',
                                   plans=conn.execute('SELECT * FROM meal_plans WHERE owner=guest() ORDER BY id DESC').fetchall(),
                                   addresses=conn.execute('SELECT address FROM local_addresses WHERE owner=guest()').fetchall())

    @app.get('/pickup/near-me', strict_slashes=False)
    def pickup_near_me():
        with closing(get_conn()) as conn:
            stores = conn.execute('''SELECT c.*, p.price, f.shop IS NOT NULL AS saved FROM collections c
                JOIN pickup_detail p ON p.href=c.href
                LEFT JOIN wa_favorites f ON f.shop=c.href AND f.owner=guest()
                WHERE c.kind='pickup' ORDER BY p.position''').fetchall()
            return render_template('pickup_near_me.html', stores=stores)

    @app.post('/api/pickup/favorite')
    def pickup_save():
        data=request.get_json()
        with closing(get_conn()) as conn,conn:
            path=data.get('path')
            kinds = {row['kind'] for row in conn.execute("SELECT kind FROM collections WHERE href=? AND kind IN ('pickup','local')",(path,))}
            if not kinds:
                abort(404)
            if not session.get('user',{}).get('signed_in'):
                next_path = '/feeds/FeaturedStoresSeeAllPlugin' if (
                    (request.referrer and '/feeds/' in request.referrer)
                    or ('local' in kinds and 'pickup' not in kinds)
                ) else '/pickup/near-me'
                return jsonify(error='auth_required', signin='/signin?next=' + quote(next_path, safe='')), 401
            if data.get('saved') is True:
                conn.execute('INSERT OR IGNORE INTO wa_favorites(shop,owner) VALUES(?,guest())',(path,))
            else:
                conn.execute('DELETE FROM wa_favorites WHERE shop=? AND owner=guest()',(path,))
            return jsonify(saved=data.get('saved') is True)

    @app.post('/merchants/logout')
    def merchant_logout():
        session.clear()
        return redirect('/merchants',303)

    @app.get('/merchants/us/en/<path:page>')
    @app.get('/merchants/partner/us/en/<path:page>')
    @app.get('/merchants/partner/manager/public/change-of-ownership/store-selection')
    @app.get('/merchants/manager/public/change-of-ownership/store-selection',defaults={'page':'ownership'})
    def merchant_guide(page='ownership'):
        if request.path in public_boundaries:
            return merchant_boundary()
        guide_path = request.path.replace('/merchants/partner/', '/merchants/', 1).rstrip('/')
        handoffs = {'linkedin': 'LinkedIn', 'youtube': 'YouTube', 'instagram': 'Instagram', 'twitter': 'X',
                    'accessibility': 'Accessibility', 'google-disclosure': 'Google Data Policy',
                    'resources/learning-center': 'Resource Library', 'download/android': 'Uber Eats for Android',
                    'download/ios': 'Uber Eats for iOS'}
        if page in handoffs:
            return render_template('boundary.html', title=handoffs[page], path=request.path)
        with closing(get_conn()) as conn:
            guide=conn.execute('SELECT * FROM merchant_pages WHERE path=?',(guide_path,)).fetchone()
            link=conn.execute('SELECT * FROM merchant_links WHERE path=?',(guide_path,)).fetchone()
            if not guide and not link and page!='ownership':abort(404)
            return render_template('merchant_guide.html',guide=guide,link=link,page=page,guide_path=guide_path,
                                   sections=json.loads(guide['blocks']) if guide else [],
                                   images=json.loads(guide['images']) if guide else [],
                                   addresses=conn.execute("SELECT address FROM wa_shops WHERE address!=''").fetchall(),
                                   links=conn.execute("SELECT * FROM merchant_links WHERE section!='Lesson'").fetchall())

    @app.route('/merchants', methods=['GET', 'POST'], strict_slashes=False)
    @app.route('/merchants/partner/us/en/s/signup', methods=['GET', 'POST'], strict_slashes=False)
    @app.get('/merchants/us/en/s/signup', strict_slashes=False)
    @app.route('/merchants/manager/auth-error/no-active-location', methods=['GET', 'POST'], strict_slashes=False)
    def merchant_pages():
        if request.method in ('GET','HEAD') and request.path.rstrip('/') in public_boundaries:
            return merchant_boundary()
        manager = '/manager/' in request.path
        signup = '/signup' in request.path
        kind = 'access' if manager else 'application'
        with closing(get_conn()) as conn, conn:
            if request.method == 'POST':
                fields = ['country'] if manager else ['first','last','email','phone','business', 'cuisine', 'address', 'sms']
                details = {key: field(key, key not in ('cuisine', 'sms','phone')) for key in fields}
                if field('store').lower()=='undefined':abort(400)
                conn.execute('INSERT OR REPLACE INTO merchant_requests VALUES (?,?,?,guest())',
                             (kind, field('store'), json.dumps(details)))
                return redirect(request.path, 303)
            saved = conn.execute('SELECT * FROM merchant_requests WHERE owner=guest() AND kind=?', (kind,)).fetchone()
            return render_template('merchants_manager.html' if manager else 'merchants_home.html',
                                   signup=signup, saved=saved, details=json.loads(saved['details']) if saved else {},
                                   links=conn.execute('SELECT * FROM merchant_links ORDER BY rowid').fetchall(),
                                   stories=conn.execute('SELECT * FROM merchant_stories ORDER BY rowid').fetchall(),
                                   businesses=conn.execute('SELECT * FROM merchant_business ORDER BY rowid').fetchall(),
                                   faqs=conn.execute('SELECT * FROM merchant_faq ORDER BY rowid').fetchall(),
                                   addresses=conn.execute("SELECT address FROM wa_shops WHERE address LIKE '%CA %' UNION SELECT address FROM local_addresses WHERE owner=guest()").fetchall(),
                                   stores=conn.execute('SELECT title FROM home_stores ORDER BY title').fetchall(),
                                   choices=conn.execute('SELECT * FROM merchant_choices ORDER BY rowid').fetchall(),
                                   solutions=conn.execute('SELECT * FROM merchant_solutions').fetchall())
