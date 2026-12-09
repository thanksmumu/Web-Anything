from __future__ import annotations

import calendar
import datetime
import json
import re
import sqlite3
from pathlib import Path
from urllib.parse import urlencode

from flask import abort, jsonify, redirect, render_template, request
from markupsafe import escape

BASE = Path(__file__).resolve().parent
TODAY = datetime.date(2026, 11, 4)
WEEKDAY_CN = ('周一', '周二', '周三', '周四', '周五', '周六', '周日')

HOT_CITIES = ('上海', '三亚', '北京', '云南', '桂林', '杭州', '成都', '日本', '邮轮')

CATEGORY_TABS = (
    {'code': '', 'label': '全部'},
    {'code': '64', 'label': '出发地参团'},
    {'code': '1048576', 'label': '私家团'},
    {'code': '2', 'label': '自由行'},
    {'code': '1024', 'label': '一日游'},
    {'code': '4', 'label': '邮轮'},
    {'code': '128', 'label': '周边游'},
    {'code': '-16', 'label': '定制旅游'},
    {'code': '8192', 'label': '亲子·游学'},
    {'code': '512', 'label': '目的地参团'},
    {'code': 'high', 'label': '高端5钻游'},
    {'code': 'featured', 'label': '精选推荐'},
)

CATEGORY_LABEL_MAP = {t['code']: t['label'] for t in CATEGORY_TABS if t['code']}

DAYS_OPTIONS = (
    {'value': '', 'label': '不限'},
    {'value': '1', 'label': '1日'},
    {'value': '2', 'label': '2日'},
    {'value': '3', 'label': '3日'},
    {'value': '4-5', 'label': '4-5日'},
    {'value': '6+', 'label': '6日及以上'},
)

PRICE_OPTIONS = (
    {'value': '', 'label': '不限'},
    {'value': '0-1000', 'label': '¥1000以下'},
    {'value': '1000-2500', 'label': '¥1000-2500'},
    {'value': '2500-5000', 'label': '¥2500-5000'},
    {'value': '5000+', 'label': '¥5000以上'},
)

TAG_OPTIONS = ('0购物', '成团保障', '私家小团', '含接送机/站', '提前2天免费退', '邮轮')

SORT_OPTIONS = (
    {'value': 'recommend', 'label': '推荐排序'},
    {'value': 'sales', 'label': '近期销量优先'},
    {'value': 'score', 'label': '好评优先'},
    {'value': 'price_asc', 'label': '价格 低→高'},
    {'value': 'price_desc', 'label': '价格 高→低'},
)

PROMO_CODES = {
    'CTRIP100': 100,
    'VACATION200': 200,
    'VIP88': 88,
}


def _default_connect():
    conn = sqlite3.connect(BASE / 'instance.db')
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_tables(conn: sqlite3.Connection) -> None:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='vacation_packages'"
    ).fetchone()
    need_seed = row is None
    if not need_seed:
        cnt = conn.execute('SELECT COUNT(*) FROM vacation_packages').fetchone()[0]
        need_seed = cnt == 0
    if need_seed:
        from tools.seed_wave2_commerce import apply_seed
        apply_seed(conn)


def _get_unread_count(conn: sqlite3.Connection) -> int:
    try:
        row = conn.execute(
            'SELECT COUNT(*) FROM notifications WHERE deleted = 0 AND is_read = 0'
        ).fetchone()
        return int(row[0]) if row else 0
    except sqlite3.Error:
        return 0


def _hydrate_pkg(row) -> dict:
    pkg = dict(row)
    pkg['gallery'] = json.loads(pkg.get('gallery_json') or '[]') or [pkg['image']]
    pkg['tags'] = json.loads(pkg.get('tags_json') or '[]')
    pkg['date_prices'] = json.loads(pkg.get('date_prices_json') or '{}')
    pkg['routes'] = json.loads(pkg.get('routes_json') or '[]')
    pkg['highlights'] = json.loads(pkg.get('highlights_json') or '[]')
    pkg['included_services'] = json.loads(pkg.get('included_services_json') or '{}')
    return pkg


def _int_clamped(raw, default: int, lo: int, hi: int) -> int:
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, val))


def _query_packages(connect, args) -> tuple[list[dict], dict]:
    destination = (args.get('destination') or args.get('q') or '').strip()
    category = (args.get('category') or '').strip()
    days = (args.get('days') or '').strip()
    price = (args.get('price') or '').strip()
    min_price = (args.get('min_price') or '').strip()
    max_price = (args.get('max_price') or '').strip()
    tag = (args.get('tag') or '').strip()
    region = (args.get('region') or '').strip()
    sort_key = (args.get('sort') or 'recommend').strip()

    # Map category name aliases to codes if passed as Chinese label
    cat_name_map = {
        '全部': '', '全部产品': '',
        '跟团游': '64', '出发地参团': '64',
        '私家团': '1048576', '出发地私家团': '1048576', '目的地私家团': '1048576',
        '自由行': '2', '出发地自由行': '2', '目的地自由行': '2',
        '一日游': '1024',
        '邮轮': '4',
        '周边游': '128', '周边': '128',
        '定制旅游': '-16', '高端游': '-16',
        '亲子·游学': '8192', '游学': '8192',
        '目的地参团': '512',
    }
    if category in cat_name_map:
        category = cat_name_map[category]
    if category == '126':
        category = ''

    conn = connect()
    try:
        _ensure_tables(conn)
        rows = conn.execute('SELECT * FROM vacation_packages ORDER BY sales DESC').fetchall()
        unread_count = _get_unread_count(conn)
    finally:
        conn.close()

    packages = [_hydrate_pkg(r) for r in rows]

    # Parse price bounds
    lo_price = int(min_price) if min_price.isdigit() else None
    hi_price = int(max_price) if max_price.isdigit() else None
    if lo_price is None and hi_price is None and price:
        if price == '0-1000':
            lo_price, hi_price = 0, 1000
        elif price == '1000-2500':
            lo_price, hi_price = 1000, 2500
        elif price == '2500-5000':
            lo_price, hi_price = 2500, 5000
        elif price == '5000+':
            lo_price, hi_price = 5000, None

    filtered = []
    for p in packages:
        if region and region not in ('全部', '精选'):
            if p['region'] != region:
                continue

        if destination and destination not in ('全部', '精选', '周边', '境内', '出境'):
            dest_l = destination.lower()
            hay = ' '.join([
                p['title'], p['subtitle'], p['destination'],
                p['destinations_search'], p['departure'], p['category'], p['region'],
            ]).lower()
            if dest_l not in hay:
                continue

        if category:
            if category == '64':
                if p['category'] != '跟团游' and p['category_code'] != '64':
                    continue
            elif category == '512':
                if p['category'] not in ('跟团游', '周边游'):
                    continue
            elif category == '1048576':
                if p['category'] != '私家团':
                    continue
            elif category == '2':
                if p['category'] != '自由行':
                    continue
            elif category == '1024':
                if p['category'] != '一日游':
                    continue
            elif category == '4':
                if p['category'] != '邮轮':
                    continue
            elif category == '128':
                if p['category'] != '周边游' and p['region'] != '周边':
                    continue
            elif category == '-16':
                if p['category'] != '定制旅游':
                    continue
            elif category == '8192':
                if p['category_code'] != '8192' and '亲子' not in p['destinations_search'] and '游学' not in p['destinations_search']:
                    continue
            elif category == 'high':
                if p['diamond'] < 5:
                    continue
            elif category == 'featured':
                if not p['is_featured']:
                    continue

        if days:
            d = int(p['days'])
            if days == '4-5':
                if d not in (4, 5):
                    continue
            elif days == '6+':
                if d < 6:
                    continue
            elif days.isdigit() and d != int(days):
                continue

        ap = int(p['adult_price'])
        if lo_price is not None and ap < lo_price:
            continue
        if hi_price is not None and ap > hi_price:
            continue

        if tag:
            tags_hay = ' '.join(p['tags']) + ' ' + p['title'] + ' ' + p['category']
            if tag not in tags_hay:
                continue

        filtered.append(p)

    if sort_key == 'sales':
        filtered.sort(key=lambda x: (-int(x['sales']), -float(x['score'])))
    elif sort_key == 'score':
        filtered.sort(key=lambda x: (-float(x['score']), -int(x['review_count'])))
    elif sort_key == 'price_asc':
        filtered.sort(key=lambda x: (int(x['adult_price']), -int(x['sales'])))
    elif sort_key == 'price_desc':
        filtered.sort(key=lambda x: (-int(x['adult_price']), -int(x['sales'])))
    else:
        # Recommend: prioritize p3541461 / p28615681 if matching, then sales & score
        filtered.sort(key=lambda x: (
            0 if x['id'] in ('p3541461', 'p28615681') else 1,
            -int(x['sales']),
            -float(x['score']),
        ))

    filters = {
        'destination': destination,
        'category': category,
        'days': days,
        'price': price,
        'min_price': min_price,
        'max_price': max_price,
        'tag': tag,
        'sort': sort_key,
        'unread_count': unread_count,
    }
    return filtered, filters


def _build_calendar_months(date_prices: dict) -> list[tuple[str, list[dict]]]:
    months = []
    for year, month in ((2026, 11), (2026, 12)):
        first_weekday, num_days = calendar.monthrange(year, month)
        # Convert Monday=0..Sunday=6 to Sunday=0..Saturday=6
        leading_blanks = (first_weekday + 1) % 7
        cells = [{'empty': True} for _ in range(leading_blanks)]
        for day_num in range(1, num_days + 1):
            iso = f'{year:04d}-{month:02d}-{day_num:02d}'
            info = date_prices.get(iso)
            if info:
                cells.append({
                    'empty': False,
                    'available': True,
                    'day': day_num,
                    'iso': iso,
                    'adult': info['adult'],
                    'child': info['child'],
                    'stock': info['stock'],
                    'tag': info.get('tag', ''),
                })
            else:
                cells.append({
                    'empty': False,
                    'available': False,
                    'day': day_num,
                    'iso': iso,
                })
        months.append((f'{year:04d}-{month:02d}', cells))
    return months


def _format_date_range(start_iso: str, days: int) -> tuple[str, str]:
    try:
        sd = datetime.date.fromisoformat(start_iso)
    except ValueError:
        sd = datetime.date(2026, 11, 9)
    ed = sd + datetime.timedelta(days=max(0, days - 1))
    s_wd = WEEKDAY_CN[sd.weekday()]
    e_wd = WEEKDAY_CN[ed.weekday()]
    if days <= 1:
        label = f"{sd.year}年{sd.month}月{sd.day}日（{s_wd}）当日往返"
    else:
        label = f"{sd.year}年{sd.month}月{sd.day}日（{s_wd}） - {ed.year}年{ed.month}月{ed.day}日（{e_wd}）"
    return ed.isoformat(), label


def _calc_pricing(pkg: dict, date_iso: str, route: dict, adults: int, children: int) -> dict:
    dp = pkg['date_prices'].get(date_iso) or {'adult': pkg['adult_price'], 'child': pkg['child_price']}
    adult_unit = int(dp['adult'])
    child_unit = int(dp['child'])
    route_delta = int(route.get('delta') or 0)
    total_pax = adults + children
    adult_subtotal = adult_unit * adults
    child_subtotal = child_unit * children
    route_extra = route_delta * total_pax
    base_subtotal = adult_subtotal + child_subtotal + route_extra
    # Bundle discount matches p3541461's classic ¥115/adult promo (or original-adult diff)
    per_adult_save = max(50, int(pkg['original_price']) - int(pkg['adult_price']))
    bundle_discount = min(base_subtotal // 4, per_adult_save * adults)
    # Note: on detail page, unit price is already discounted起价; show transparent breakdown
    # To make review match detail cleanly: base_subtotal = (adult_unit + delta)*adults + (child_unit + delta)*children
    # and show original gross vs bundle discount clearly!
    gross_adult = max(adult_unit, int(pkg['original_price']))
    gross_subtotal = (gross_adult * adults) + (child_unit * children) + route_extra
    real_bundle_discount = max(0, gross_subtotal - base_subtotal)
    initial_ins = 29 * total_pax
    initial_total = max(1, base_subtotal + initial_ins)
    return {
        'adult_unit': gross_adult,
        'net_adult_unit': adult_unit,
        'child_unit': child_unit,
        'adult_subtotal': gross_adult * adults,
        'child_subtotal': child_subtotal,
        'route_extra': route_extra,
        'base_subtotal': gross_subtotal,
        'net_subtotal': base_subtotal,
        'bundle_discount': real_bundle_discount,
        'initial_ins': initial_ins,
        'initial_total': initial_total,
    }


def _render_home_cards_html(pkgs: list[dict]) -> str:
    items = []
    for p in pkgs[:8]:
        url = f"/vacations/detail/{escape(p['id'])}"
        title = escape(p['title'])
        sub = escape(p['subtitle'])
        full_title = f"{title}·{sub}"
        items.append(
            f'<li class="">'
            f'<a class="product_pic" href="{url}">'
            f'<img src="{escape(p["image"])}" alt="{full_title}" style="opacity: 1;">'
            f'</a>'
            f'<h3><a title="{full_title}" class="home-clamp-text" href="{url}">{title}·{sub}</a></h3>'
            f'<div class="product_info">'
            f'<span class="product_price"><dfn>¥</dfn><strong>{int(p["adult_price"])}</strong><em>起</em></span>'
            f'<span class="product_comment">{p["score"]:.1f}分 | 已售{int(p["sales"])}</span>'
            f'</div>'
            f'</li>'
        )
    return ''.join(items)


def _patch_vacation_home_html(html: str, all_pkgs: list[dict]) -> str:
    # Inject vacation-book.css for clean responsive fixes
    if '/assets/vacation-book.css' not in html:
        html = html.replace(
            '</head>',
            '<link rel="stylesheet" href="/assets/vacation-book.css"></head>',
            1,
        )

    # Hydrate each .index_product section's .product_list with real DB packages & verified local photos
    region_groups = {
        'around_product': [p for p in all_pkgs if p['region'] == '周边'],
        'domestic_product': [p for p in all_pkgs if p['region'] == '境内'],
        'international_product': [p for p in all_pkgs if p['region'] in ('出境', '邮轮')],
        'cruise_product': [p for p in all_pkgs if p['category'] == '邮轮' or p['region'] == '邮轮'] + [p for p in all_pkgs if p['destination'] == '三亚'],
        'ttd_product': [p for p in all_pkgs if p['category'] in ('一日游', '私家团', '周边游')],
    }
    # Ensure p3541461 is first in around_product so legacy selector a[href="/vacations/detail/p3541461"] matches
    around = region_groups['around_product']
    around.sort(key=lambda x: (0 if x['id'] == 'p3541461' else (1 if x['id'] == 'p28615681' else 2), -int(x['sales'])))

    for cls, group_pkgs in region_groups.items():
        marker = f'<div class="index_product {cls}">'
        idx = html.find(marker)
        if idx == -1 or not group_pkgs:
            continue
        ul_start = html.find('<ul class="product_list">', idx)
        if ul_start == -1:
            continue
        ul_end = html.find('</ul>', ul_start)
        if ul_end == -1:
            continue
        cards_html = _render_home_cards_html(group_pkgs)
        html = html[:ul_start + len('<ul class="product_list">')] + cards_html + html[ul_end:]

    # Replace any remaining lazy-load gray placeholder icons with real local vacation photography
    fallback_imgs = [
        '/assets/vacations/fda76966b1e78b9b03d2d3df.jpg',
        '/assets/vacations/c4f46bf1f6f86953f49da18b.jpg',
        '/assets/vacations/46aa8c2790aa5801781d7fd5.jpg',
        '/assets/vacations/6e87d75994128d384653d3ad.jpg',
    ]
    ph = '/assets/vacations/7af74c4e18cf5e80da3574dd.png'
    fb_i = 0
    while ph in html:
        html = html.replace(ph, fallback_imgs[fb_i % len(fallback_imgs)], 1)
        fb_i += 1

    return html


def install(app, connect=None):
    db_connect = connect if connect is not None else _default_connect

    @app.get('/vacations')
    def vacation_home():
        conn = db_connect()
        try:
            _ensure_tables(conn)
            all_pkgs = [_hydrate_pkg(r) for r in conn.execute('SELECT * FROM vacation_packages ORDER BY sales DESC').fetchall()]
        finally:
            conn.close()
        html = render_template('capture-vacation-home.html')
        return _patch_vacation_home_html(html, all_pkgs)

    @app.get('/api/vacations/search')
    def api_vacations_search():
        packages, filters = _query_packages(db_connect, request.args)
        lite = [
            {
                'id': p['id'],
                'title': p['title'],
                'subtitle': p['subtitle'],
                'departure': p['departure'],
                'destination': p['destination'],
                'days': p['days'],
                'nights': p['nights'],
                'category': p['category'],
                'diamond': p['diamond'],
                'score': p['score'],
                'sales': p['sales'],
                'review_count': p['review_count'],
                'adult_price': p['adult_price'],
                'original_price': p['original_price'],
                'image': p['image'],
                'tags': p['tags'],
                'region': p['region'],
                'url': f"/vacations/detail/{p['id']}",
            }
            for p in packages
        ]
        return jsonify({'packages': lite, 'count': len(lite), 'filters': filters})

    @app.get('/vacations/results')
    def vacation_results():
        state = request.args.get('state', '').strip()
        if state in ('loading', 'error'):
            return render_template('capture-vacation-results-' + state + '.html')

        packages, filters = _query_packages(db_connect, request.args)

        def build_url(**overrides) -> str:
            params = {
                'destination': filters['destination'],
                'category': filters['category'],
                'days': filters['days'],
                'price': filters['price'],
                'min_price': filters['min_price'],
                'max_price': filters['max_price'],
                'tag': filters['tag'],
                'sort': filters['sort'] if filters['sort'] != 'recommend' else '',
            }
            params.update(overrides)
            clean = {k: v for k, v in params.items() if v}
            return '/vacations/results' + ('?' + urlencode(clean) if clean else '')

        dest_title = filters['destination'] or '热门目的地'
        page_title = f'{dest_title}旅游线路推荐与报价 - 携程旅游'
        has_active_filters = any([
            filters['destination'], filters['category'], filters['days'],
            filters['price'], filters['min_price'], filters['max_price'], filters['tag'],
        ])

        return render_template(
            'vacation_results.html',
            page_title=page_title,
            packages=packages,
            filters=filters,
            hot_cities=HOT_CITIES,
            category_tabs=CATEGORY_TABS,
            days_options=DAYS_OPTIONS,
            price_options=PRICE_OPTIONS,
            tag_options=TAG_OPTIONS,
            sort_options=SORT_OPTIONS,
            active_category_label=CATEGORY_LABEL_MAP.get(filters['category'], ''),
            has_active_filters=has_active_filters,
            unread_count=filters['unread_count'],
            build_url=build_url,
        )

    @app.get('/vacations/detail/<pkg_id>')
    def vacation_detail(pkg_id: str):
        if request.args.get('state') == 'error':
            return render_template('capture-vacation-error.html')

        conn = db_connect()
        try:
            _ensure_tables(conn)
            row = conn.execute('SELECT * FROM vacation_packages WHERE id = ?', (pkg_id,)).fetchone()
            if not row:
                abort(404)
            pkg = _hydrate_pkg(row)
            unread_count = _get_unread_count(conn)
        finally:
            conn.close()

        req_date = (request.args.get('date') or '').strip()
        if req_date in pkg['date_prices']:
            selected_date = req_date
        elif '2026-11-09' in pkg['date_prices']:
            selected_date = '2026-11-09'
        else:
            selected_date = sorted(pkg['date_prices'].keys())[0]

        routes = pkg['routes']
        req_route = (request.args.get('route') or 'A').strip().upper()
        route = next((r for r in routes if r['code'] == req_route), routes[0])
        adults = _int_clamped(request.args.get('adults'), 2, 1, 9)
        children = _int_clamped(request.args.get('children'), 0, 0, 6)

        current_date_info = pkg['date_prices'][selected_date]
        calendar_months = _build_calendar_months(pkg['date_prices'])
        _, date_range_label = _format_date_range(selected_date, pkg['days'])
        pricing = _calc_pricing(pkg, selected_date, route, adults, children)

        review_qs = urlencode({
            'pkg': pkg['id'],
            'date': selected_date,
            'route': route['code'],
            'adults': adults,
            'children': children,
        })
        capture_state = 'vacation-selected' if req_date else 'vacation-detail'

        return render_template(
            'vacation_detail.html',
            pkg=pkg,
            selected_date=selected_date,
            selected_route=route['code'],
            adults=adults,
            children=children,
            current_date_info=current_date_info,
            calendar_months=calendar_months,
            date_range_label=date_range_label,
            initial_total=pricing['net_subtotal'],
            initial_savings=pricing['bundle_discount'],
            review_url=f'/vacations/review?{review_qs}',
            capture_state=capture_state,
            unread_count=unread_count,
        )

    @app.get('/vacations/review')
    def vacation_review():
        pkg_id = (request.args.get('pkg') or 'p3541461').strip()
        conn = db_connect()
        try:
            _ensure_tables(conn)
            row = conn.execute('SELECT * FROM vacation_packages WHERE id = ?', (pkg_id,)).fetchone()
            if not row:
                row = conn.execute('SELECT * FROM vacation_packages ORDER BY sales DESC LIMIT 1').fetchone()
            if not row:
                abort(404)
            pkg = _hydrate_pkg(row)
            passengers = [
                dict(r)
                for r in conn.execute(
                    'SELECT * FROM frequent_passengers ORDER BY is_default DESC, id ASC'
                ).fetchall()
            ]
            profile_row = conn.execute('SELECT * FROM user_profile WHERE id = 1').fetchone()
            profile = dict(profile_row) if profile_row else {}
        finally:
            conn.close()

        req_date = (request.args.get('date') or '2026-11-09').strip()
        start_date = req_date if req_date in pkg['date_prices'] else sorted(pkg['date_prices'].keys())[0]
        routes = pkg['routes']
        req_route = (request.args.get('route') or 'A').strip().upper()
        route = next((r for r in routes if r['code'] == req_route), routes[0])
        adults = _int_clamped(request.args.get('adults'), 2, 1, 9)
        children = _int_clamped(request.args.get('children'), 0, 0, 6)
        total_pax = adults + children
        rooms = max(1, (adults + 1) // 2)

        end_date, date_range_label = _format_date_range(start_date, pkg['days'])
        pricing = _calc_pricing(pkg, start_date, route, adults, children)

        # Build traveler form slots pre-populated with frequent passengers where available
        traveler_slots = []
        for i in range(total_pax):
            is_adult = i < adults
            fp = passengers[i] if i < len(passengers) else {}
            traveler_slots.append({
                'label': '成人' if is_adult else '儿童',
                'prefill_name': fp.get('name', ''),
                'prefill_id_type': fp.get('id_type', '身份证'),
                'prefill_id_number': fp.get('id_number', ''),
                'prefill_phone': fp.get('phone', ''),
            })

        contact_prefill = {
            'name': (passengers[0]['name'] if passengers else profile.get('real_name', '')),
            'phone': (passengers[0]['phone'] if passengers else profile.get('phone', '')),
            'email': profile.get('email', ''),
        }

        back_qs = urlencode({
            'date': start_date,
            'route': route['code'],
            'adults': adults,
            'children': children,
        })

        return render_template(
            'vacation_review.html',
            pkg=pkg,
            route=route,
            start_date=start_date,
            end_date=end_date,
            date_range_label=date_range_label,
            adults=adults,
            children=children,
            total_pax=total_pax,
            rooms=rooms,
            passengers=passengers,
            traveler_slots=traveler_slots,
            contact_prefill=contact_prefill,
            pricing=pricing,
            back_url=f"/vacations/detail/{pkg['id']}?{back_qs}",
            error_msg=request.args.get('error', ''),
        )

    @app.post('/vacations/create-order')
    def vacation_create_order():
        pkg_id = (request.form.get('pkg_id') or 'p3541461').strip()
        req_date = (request.form.get('date') or '2026-11-09').strip()
        req_route = (request.form.get('route') or 'A').strip().upper()
        adults = _int_clamped(request.form.get('adults'), 2, 1, 9)
        children = _int_clamped(request.form.get('children'), 0, 0, 6)
        submit_action = (request.form.get('submit_action') or 'pay').strip()

        traveler_names = [x.strip() for x in request.form.getlist('traveler_name') if x.strip()]
        traveler_id_types = request.form.getlist('traveler_id_type')
        traveler_id_numbers = [x.strip() for x in request.form.getlist('traveler_id_number')]
        contact_name = (request.form.get('contact_name') or '').strip()
        contact_phone = (request.form.get('contact_phone') or '').strip()
        contact_email = (request.form.get('contact_email') or '').strip()
        contact_wechat = (request.form.get('contact_wechat') or '').strip()
        ins_travel = request.form.get('ins_travel') == '1'
        ins_cancel = request.form.get('ins_cancel') == '1'
        coupon_amount = _int_clamped(request.form.get('coupon_amount'), 0, 0, 500)
        promo_code = (request.form.get('promo_code') or '').strip().upper()
        need_invoice = request.form.get('need_invoice') == '1'
        invoice_title = (request.form.get('invoice_title') or '').strip()
        invoice_tax_no = (request.form.get('invoice_tax_no') or '').strip()
        remark = (request.form.get('remark') or '').strip()
        agree_terms = request.form.get('agree_terms') == '1'

        def _bounce(msg: str):
            qs = urlencode({
                'pkg': pkg_id,
                'date': req_date,
                'route': req_route,
                'adults': adults,
                'children': children,
                'error': msg,
            })
            return redirect(f'/vacations/review?{qs}')

        if not agree_terms:
            return _bounce('请先阅读并勾选同意预订须知与旅游合同条款')
        if not traveler_names or len(traveler_names[0]) < 2:
            return _bounce('请至少填写首位出行旅客的真实姓名（不少于2个字符）')
        primary_doc = traveler_id_numbers[0] if traveler_id_numbers else ''
        if len(primary_doc) < 6:
            return _bounce('请填写首位旅客有效的身份证或护照证件号码')
        if len(contact_name) < 2 or not re.fullmatch(r'1\d{10}', contact_phone):
            return _bounce('请填写有效的联系人姓名与11位中国大陆联系手机号')

        conn = db_connect()
        try:
            _ensure_tables(conn)
            row = conn.execute('SELECT * FROM vacation_packages WHERE id = ?', (pkg_id,)).fetchone()
            if not row:
                abort(404)
            pkg = _hydrate_pkg(row)

            start_date = req_date if req_date in pkg['date_prices'] else sorted(pkg['date_prices'].keys())[0]
            route = next((r for r in pkg['routes'] if r['code'] == req_route), pkg['routes'][0])
            end_date, _ = _format_date_range(start_date, pkg['days'])
            total_pax = adults + children
            pricing = _calc_pricing(pkg, start_date, route, adults, children)

            # Authoritative server-side pricing
            ins_cost = (29 * total_pax if ins_travel else 0) + (45 * total_pax if ins_cancel else 0)
            valid_coupon = 0
            if coupon_amount == 60 and pricing['base_subtotal'] >= 500:
                valid_coupon = 60
            elif coupon_amount == 120 and pricing['base_subtotal'] >= 1500:
                valid_coupon = 120
            elif coupon_amount == 260 and pricing['base_subtotal'] >= 3000:
                valid_coupon = 260
            promo_discount = PROMO_CODES.get(promo_code, 0)
            final_total = max(1, pricing['net_subtotal'] + ins_cost - valid_coupon - promo_discount)

            is_draft = submit_action == 'draft'
            order_status = '待支付' if is_draft else '待出行'
            pax_summary = f'{adults}成人' + (f'{children}儿童' if children > 0 else '')
            passenger_label = '、'.join(traveler_names)
            subtitle = f"{route['name']} · {pax_summary} ({start_date} 至 {end_date})"

            if is_draft:
                timeline = (
                    f"2026-11-04 10:30 创建并暂存旅游订单（{pkg['title']}，{pax_summary}）"
                    f"|2026-11-04 10:30 等待完成在线支付 ¥{final_total:g}（名额保留24小时）"
                )
            else:
                timeline = (
                    f"2026-11-04 10:30 创建旅游度假订单（{pkg['title']}，{pax_summary}）"
                    f"|2026-11-04 10:30 在线支付成功 ¥{final_total:g}，资源已确认并分配出行管家"
                )

            meta = {
                'pkg_id': pkg['id'],
                'route_code': route['code'],
                'route_name': route['name'],
                'service': route['name'],
                'seat': pax_summary,
                'adults': adults,
                'children': children,
                'rooms': max(1, (adults + 1) // 2),
                'start_date': start_date,
                'return_date': end_date,
                'trip': 'round',
                'travelers': traveler_names,
                'primary_id_type': traveler_id_types[0] if traveler_id_types else '身份证',
                'document': primary_doc,
                'contact_name': contact_name,
                'phone': contact_phone,
                'email': contact_email,
                'wechat': contact_wechat,
                'ins_travel': ins_travel,
                'ins_cancel': ins_cancel,
                'ins_cost': ins_cost,
                'coupon_discount': valid_coupon,
                'promo_code': promo_code if promo_discount else '',
                'promo_discount': promo_discount,
                'need_invoice': need_invoice,
                'invoice_title': invoice_title,
                'invoice_tax_no': invoice_tax_no,
                'remark': remark,
            }

            conn.execute('BEGIN IMMEDIATE')
            count = conn.execute('SELECT COUNT(*) FROM orders').fetchone()[0]
            seq = count + 1
            ident = f'CT26{seq:04d}'
            while conn.execute('SELECT 1 FROM orders WHERE id = ?', (ident,)).fetchone():
                seq += 1
                ident = f'CT26{seq:04d}'

            conn.execute(
                '''
                INSERT INTO orders (
                    id, kind, origin, destination, travel_date, passenger, total,
                    status, timeline, created_at, title, subtitle, meta_json, deleted
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,0)
                ''',
                (
                    ident,
                    'vacation',
                    pkg['departure'],
                    pkg['destination'],
                    start_date,
                    passenger_label,
                    float(final_total),
                    order_status,
                    timeline,
                    '2026-11-04 10:30',
                    pkg['title'],
                    subtitle,
                    json.dumps(meta, ensure_ascii=False),
                ),
            )
            conn.execute(
                '''
                INSERT INTO booking_details (order_id, service, seat, phone, document, trip, return_date)
                VALUES (?,?,?,?,?,?,?)
                ''',
                (ident, route['name'], pax_summary, contact_phone, primary_doc, 'round', end_date),
            )

            notif_title = (
                f"旅游订单已暂存待支付：{pkg['title']}（{start_date}出发）"
                if is_draft
                else f"旅游度假预订成功：{pkg['title']}（{start_date}出发）"
            )
            notif_content = (
                f"尊敬的黄金贵宾，您的旅游订单 {ident} 已暂存！产品：{pkg['title']}（{route['name']}），出行人：{passenger_label}，待付金额 ¥{final_total:g}，请尽快完成支付以锁定团期席位。"
                if is_draft
                else f"尊敬的黄金贵宾，您的旅游度假订单 {ident} 已支付确认！产品：{pkg['title']}（{route['name']}），{start_date}出发，出行人：{passenger_label}，实付 ¥{final_total:g}。出团通知书将发送至联系手机 {contact_phone}。"
            )
            conn.execute(
                '''
                INSERT INTO notifications (title, category, content, sent_at, is_read, order_id, deleted)
                VALUES (?,?,?,?,0,?,0)
                ''',
                (notif_title, '订单提醒', notif_content, '2026-11-04 10:30', ident),
            )
            conn.commit()
        finally:
            conn.close()

        return redirect('/orders/' + ident)
