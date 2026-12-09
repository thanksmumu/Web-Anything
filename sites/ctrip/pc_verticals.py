from __future__ import annotations

import datetime
import json
from flask import abort, jsonify, redirect, render_template, request

from account import ORDER_KIND_LABELS, get_session_state
from community_store import (
    create_unified_order,
    load_community_detail,
    load_community_feed,
    safe_json,
)


def _load_passengers(conn):
    rows = [dict(r) for r in conn.execute('SELECT * FROM frequent_passengers ORDER BY is_default DESC, id ASC').fetchall()]
    if not rows:
        rows = [{'id': 1, 'name': '林小雨', 'phone': '13800138026', 'id_number': '310101199406182218'}]
    return rows


def _base_pc_ctx(connect, active_nav: str, page_title: str) -> dict:
    state = get_session_state(connect)
    conn = connect()
    try:
        mstate = conn.execute('SELECT daily_signed_in FROM mobile_state WHERE id = 1').fetchone()
        signed_today = bool(mstate['daily_signed_in']) if mstate else False
        order_count = int(conn.execute('SELECT COUNT(*) FROM orders WHERE deleted = 0').fetchone()[0])
    finally:
        conn.close()
    return {
        'session_state': state,
        'active_nav': active_nav,
        'page_title': page_title,
        'daily_signed_in': signed_today,
        'order_count': order_count,
    }


def install(app, connect):
    # ------------------------------------------------------------------
    # 1. PC 门票·玩乐 (/attractions & /attractions/ticket/<ticket_id>)
    # ------------------------------------------------------------------
    @app.get('/attractions')
    def pc_attractions():
        city = (request.args.get('city') or '全部').strip()
        category = (request.args.get('category') or '全部').strip()
        q = (request.args.get('q') or '').strip()
        sort = (request.args.get('sort') or 'heat').strip()

        conn = connect()
        try:
            all_rows = [dict(r) for r in conn.execute('SELECT * FROM scenic_tickets ORDER BY heat DESC, score DESC').fetchall()]
            fav_ids = {
                r['item_id']
                for r in conn.execute("SELECT item_id FROM favorites WHERE item_type = 'ticket'").fetchall()
            }
        finally:
            conn.close()

        cities = ['全部'] + list(dict.fromkeys(r['city'] for r in all_rows))
        categories = ['全部'] + list(dict.fromkeys(r['category'] for r in all_rows if r.get('category')))

        tickets = []
        for r in all_rows:
            r['skus'] = safe_json(r.get('skus_json'), [])
            r['tag_list'] = [t.strip() for t in (r.get('tags') or '').split(',') if t.strip()]
            r['is_fav'] = r['id'] in fav_ids
            if city != '全部' and r['city'] != city:
                continue
            if category != '全部' and r['category'] != category:
                continue
            if q:
                ql = q.lower()
                hay = f"{r['name']} {r['city']} {r['category']} {r['tags']} {r['summary']}".lower()
                if ql not in hay:
                    continue
            tickets.append(r)

        if sort == 'price_asc':
            tickets.sort(key=lambda x: float(x['price']))
        elif sort == 'score_desc':
            tickets.sort(key=lambda x: float(x['score']), reverse=True)

        ctx = _base_pc_ctx(connect, 'attractions', '门票·玩乐预订 - 携程旅行网')
        ctx.update({
            'tickets': tickets,
            'cities': cities,
            'categories': categories,
            'selected_city': city,
            'selected_category': category,
            'search_q': q,
            'sort': sort,
            'total_available': len(all_rows),
        })
        return render_template('pc_attractions.html', **ctx)

    @app.get('/attractions/ticket/<ticket_id>')
    def pc_ticket_detail(ticket_id: str):
        conn = connect()
        try:
            row = conn.execute('SELECT * FROM scenic_tickets WHERE id = ?', (ticket_id,)).fetchone()
            if not row:
                abort(404)
            ticket = dict(row)
            ticket['skus'] = safe_json(ticket.get('skus_json'), [])
            if not ticket['skus']:
                ticket['skus'] = [{'name': '成人标准门票', 'price': ticket['price'], 'rule': '凭身份证直接入园 · 随时退'}]
            ticket['tag_list'] = [t.strip() for t in (ticket.get('tags') or '').split(',') if t.strip()]
            is_fav = bool(
                conn.execute(
                    "SELECT 1 FROM favorites WHERE item_type = 'ticket' AND item_id = ?",
                    (ticket_id,),
                ).fetchone()
            )
            related = [
                dict(r)
                for r in conn.execute(
                    'SELECT * FROM scenic_tickets WHERE id != ? ORDER BY CASE WHEN city = ? THEN 0 ELSE 1 END, heat DESC LIMIT 4',
                    (ticket_id, ticket['city']),
                ).fetchall()
            ]
            passengers = _load_passengers(conn)
        finally:
            conn.close()

        ctx = _base_pc_ctx(connect, 'attractions', f"{ticket['name']}门票预订 - 携程旅行网")
        ctx.update({
            'ticket': ticket,
            'is_fav': is_fav,
            'related': related,
            'passengers': passengers,
            'default_date': '2026-11-06',
        })
        return render_template('pc_ticket_detail.html', **ctx)

    @app.post('/attractions/create-order')
    def pc_ticket_create_order():
        ticket_id = (request.form.get('ticket_id') or '').strip()
        sku_idx = int(request.form.get('sku_idx') or 0)
        visit_date = (request.form.get('visit_date') or '2026-11-06').strip()
        quantity = max(1, min(10, int(request.form.get('quantity') or 1)))
        passenger = (request.form.get('passenger') or '林小雨').strip()
        phone = (request.form.get('phone') or '13800138026').strip()
        pay_method = (request.form.get('pay_method') or 'wallet').strip()

        conn = connect()
        try:
            row = conn.execute('SELECT * FROM scenic_tickets WHERE id = ?', (ticket_id,)).fetchone()
            if not row:
                abort(404)
            ticket = dict(row)
            skus = safe_json(ticket.get('skus_json'), [])
            chosen = skus[sku_idx] if 0 <= sku_idx < len(skus) else {'name': '成人标准门票', 'price': ticket['price']}
            unit_price = float(chosen.get('price', ticket['price']))
            total = round(unit_price * quantity, 2)
            sku_name = chosen.get('name') or '标准门票'

            ident, _ = create_unified_order(
                conn,
                kind='ticket',
                origin=ticket['city'],
                destination=ticket['name'],
                travel_date=visit_date,
                passenger=passenger,
                total=total,
                title=f"{ticket['name']} · {sku_name}",
                subtitle=f"{ticket['city']} · {visit_date}入园 · {quantity}张 · {chosen.get('rule', '刷身份证入园')}",
                service_label=ticket['name'],
                seat_label=f"{sku_name} × {quantity}",
                phone=phone,
                meta={'ticket_id': ticket_id, 'sku_name': sku_name, 'quantity': quantity, 'image': ticket['image']},
                pay_method=pay_method,
                source='pc',
            )
        finally:
            conn.close()
        return redirect(f'/orders/{ident}')

    # ------------------------------------------------------------------
    # 2. PC 用车频道 (/cars/rental, /cars/transfers, /cars/charter)
    # ------------------------------------------------------------------
    def _render_pc_cars(mode: str):
        city = (request.args.get('city') or '全部').strip()
        category = (request.args.get('category') or '全部').strip()
        q = (request.args.get('q') or '').strip()

        conn = connect()
        try:
            mode_rows = [
                dict(r)
                for r in conn.execute(
                    'SELECT * FROM car_services WHERE mode = ? ORDER BY price ASC',
                    (mode,),
                ).fetchall()
            ]
            all_cities_rows = conn.execute('SELECT DISTINCT city FROM car_services WHERE mode = ?', (mode,)).fetchall()
            passengers = _load_passengers(conn)
        finally:
            conn.close()

        cities = ['全部'] + [r['city'] for r in all_cities_rows if r['city']]
        categories = ['全部'] + list(dict.fromkeys(r['category'] for r in mode_rows if r.get('category')))

        cars = []
        for c in mode_rows:
            c['tag_list'] = [t.strip() for t in (c.get('tags') or '').split(',') if t.strip()]
            if city != '全部' and c['city'] != city:
                continue
            if category != '全部' and c['category'] != category:
                continue
            if q:
                ql = q.lower()
                if ql not in f"{c['name']} {c['city']} {c['pickup']} {c['spec']} {c['tags']}".lower():
                    continue
            cars.append(c)

        mode_meta = {
            'rental': {'title': '国内/境外租车 - 携程用车', 'label': '国内租车', 'unit': '天'},
            'transfer': {'title': '接送机·接送站 - 携程用车', 'label': '接送机/站', 'unit': '趟'},
            'charter': {'title': '按天包车游 - 携程用车', 'label': '按天包车游', 'unit': '天'},
        }[mode]

        ctx = _base_pc_ctx(connect, 'cars', mode_meta['title'])
        ctx.update({
            'mode': mode,
            'mode_meta': mode_meta,
            'cars': cars,
            'cities': cities,
            'categories': categories,
            'selected_city': city,
            'selected_category': category,
            'search_q': q,
            'passengers': passengers,
            'default_date': '2026-11-06',
        })
        return render_template('pc_cars.html', **ctx)

    @app.get('/cars/rental')
    def pc_car_rental():
        return _render_pc_cars('rental')

    @app.get('/cars/transfers')
    def pc_car_transfers():
        return _render_pc_cars('transfer')

    @app.get('/cars/charter')
    def pc_car_charter():
        return _render_pc_cars('charter')

    @app.post('/cars/create-order')
    def pc_car_create_order():
        car_id = (request.form.get('car_id') or '').strip()
        use_date = (request.form.get('use_date') or '2026-11-06').strip()
        days = max(1, min(14, int(request.form.get('days') or 1)))
        passenger = (request.form.get('passenger') or '林小雨').strip()
        phone = (request.form.get('phone') or '13800138026').strip()
        extra_note = (request.form.get('extra_note') or '').strip()
        pay_method = (request.form.get('pay_method') or 'wallet').strip()

        conn = connect()
        try:
            row = conn.execute('SELECT * FROM car_services WHERE id = ?', (car_id,)).fetchone()
            if not row:
                abort(404)
            car = dict(row)
            mult = 1 if car['mode'] == 'transfer' else days
            total = round(float(car['price']) * mult, 2)
            mode_label = {'rental': '自驾租车', 'transfer': '专车接送机', 'charter': '司导包车游'}.get(car['mode'], '用车服务')
            seat_label = f"{car['category']} · {car['spec']}" + (f" · {days}天" if car['mode'] != 'transfer' else ' · 单程专车')

            ident, _ = create_unified_order(
                conn,
                kind='car',
                origin=car['city'],
                destination=extra_note or car['pickup'],
                travel_date=use_date,
                passenger=passenger,
                total=total,
                title=f"{car['city']}{mode_label} · {car['name']}",
                subtitle=f"取车/上车：{car['pickup']} · {seat_label}" + (f" · 备注：{extra_note}" if extra_note else ''),
                service_label=f"{mode_label} {car['name']}",
                seat_label=seat_label,
                phone=phone,
                meta={'car_id': car_id, 'mode': car['mode'], 'days': mult, 'pickup': car['pickup'], 'image': car['image']},
                pay_method=pay_method,
                source='pc',
            )
        finally:
            conn.close()
        return redirect(f'/orders/{ident}')

    # ------------------------------------------------------------------
    # 3. PC 汽车票·船票 (/buses & /ferries)
    # ------------------------------------------------------------------
    def _render_pc_bus_ferry(service_type: str):
        origin = (request.args.get('origin') or '').strip()
        destination = (request.args.get('destination') or '').strip()
        travel_date = (request.args.get('date') or '2026-11-06').strip()

        conn = connect()
        try:
            all_rows = [
                dict(r)
                for r in conn.execute(
                    'SELECT * FROM bus_ferry_routes WHERE service_type = ? ORDER BY depart_time ASC, price ASC',
                    (service_type,),
                ).fetchall()
            ]
            passengers = _load_passengers(conn)
        finally:
            conn.close()

        routes = []
        for r in all_rows:
            if origin and origin not in r['origin'] and origin not in r['station']:
                continue
            if destination and destination not in r['destination'] and destination not in r['arrive_station']:
                continue
            routes.append(r)

        hot_pairs = list(dict.fromkeys((r['origin'], r['destination']) for r in all_rows))[:6]
        ctx = _base_pc_ctx(
            connect,
            'transport',
            '汽车票预订 - 携程旅行网' if service_type == 'bus' else '船票·游船预订 - 携程旅行网',
        )
        ctx.update({
            'service_type': service_type,
            'routes': routes,
            'hot_pairs': hot_pairs,
            'origin': origin,
            'destination': destination,
            'travel_date': travel_date,
            'passengers': passengers,
        })
        return render_template('pc_bus_ferry.html', **ctx)

    @app.get('/buses')
    def pc_buses():
        return _render_pc_bus_ferry('bus')

    @app.get('/ferries')
    def pc_ferries():
        return _render_pc_bus_ferry('ferry')

    @app.post('/bus-ferry/create-order')
    def pc_bus_ferry_create_order():
        route_id = (request.form.get('route_id') or '').strip()
        travel_date = (request.form.get('travel_date') or '2026-11-06').strip()
        quantity = max(1, min(6, int(request.form.get('quantity') or 1)))
        passenger = (request.form.get('passenger') or '林小雨').strip()
        phone = (request.form.get('phone') or '13800138026').strip()
        pay_method = (request.form.get('pay_method') or 'wallet').strip()

        conn = connect()
        try:
            row = conn.execute('SELECT * FROM bus_ferry_routes WHERE id = ?', (route_id,)).fetchone()
            if not row:
                abort(404)
            rt = dict(row)
            total = round(float(rt['price']) * quantity, 2)
            kind = 'ferry' if rt['service_type'] == 'ferry' else 'bus'
            kind_cn = '船票' if kind == 'ferry' else '汽车票'

            ident, _ = create_unified_order(
                conn,
                kind=kind,
                origin=rt['origin'],
                destination=rt['destination'],
                travel_date=travel_date,
                passenger=passenger,
                total=total,
                title=f"{rt['origin']} → {rt['destination']} {kind_cn}",
                subtitle=f"{rt['station']}({rt['depart_time']}) → {rt['arrive_station']}({rt['arrive_time']}) · {rt['vehicle']} · {quantity}张",
                service_label=f"{rt['vehicle']} {rt['depart_time']}",
                seat_label=f"标准座席 × {quantity}",
                phone=phone,
                meta={'route_id': route_id, 'station': rt['station'], 'arrive_station': rt['arrive_station'], 'quantity': quantity},
                pay_method=pay_method,
                source='pc',
            )
        finally:
            conn.close()
        return redirect(f'/orders/{ident}')

    # ------------------------------------------------------------------
    # 4. PC 攻略社区 (/guides/community & /guides/community/<slug>)
    #    100% SQLite-synced with Mobile /m/community & /m/community/<slug>!
    # ------------------------------------------------------------------
    @app.get('/guides/community')
    def pc_guide_community():
        city = (request.args.get('city') or '全部').strip()
        tab = (request.args.get('tab') or 'plaza').strip()
        q = (request.args.get('q') or '').strip()

        conn = connect()
        try:
            feed = load_community_feed(conn, city=city, tab=tab, q=q)
        finally:
            conn.close()

        ctx = _base_pc_ctx(connect, 'guides', '同路人社区·目的地攻略 - 携程旅行网')
        ctx.update(feed)
        ctx.update({
            'selected_city': city,
            'active_comm_tab': tab,
            'search_q': q,
        })
        return render_template('pc_community.html', **ctx)

    @app.get('/guides/community/<slug>')
    def pc_guide_community_detail(slug: str):
        conn = connect()
        try:
            post, comments, related = load_community_detail(conn, slug)
        finally:
            conn.close()
        if not post:
            abort(404)

        ctx = _base_pc_ctx(connect, 'guides', f"{post['post_title']} - 携程社区")
        ctx.update({
            'post': post,
            'comments': comments,
            'related': related,
        })
        return render_template('pc_community_detail.html', **ctx)

    # ------------------------------------------------------------------
    # 5. PC 携程钱包与金融服务 (/finance) + Shared Top-up & Coupon APIs
    # ------------------------------------------------------------------
    @app.get('/finance')
    def pc_finance():
        conn = connect()
        try:
            recent_orders = [
                dict(r)
                for r in conn.execute(
                    'SELECT id, kind, title, total, status, created_at, travel_date FROM orders WHERE deleted = 0 ORDER BY created_at DESC, id DESC LIMIT 12'
                ).fetchall()
            ]
            for o in recent_orders:
                o['kind_label'] = ORDER_KIND_LABELS.get(o['kind'], '旅行订单')
            gifts = [dict(r) for r in conn.execute('SELECT * FROM gift_cards ORDER BY sales_rank ASC LIMIT 4').fetchall()]
        finally:
            conn.close()

        ctx = _base_pc_ctx(connect, 'finance', '携程钱包·金融服务 - 携程旅行网')
        ctx.update({
            'recent_orders': recent_orders,
            'gifts': gifts,
        })
        return render_template('pc_finance.html', **ctx)

    @app.post('/api/wallet/topup')
    def api_wallet_topup():
        payload = request.get_json(silent=True) or request.form or {}
        try:
            amount = round(float(payload.get('amount') or 0), 2)
        except (TypeError, ValueError):
            amount = 0.0
        if amount <= 0 or amount > 50000:
            return jsonify({'ok': False, 'error': '充值金额需在 ¥1 ~ ¥50,000 之间'}), 400
        now_str = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
        conn = connect()
        try:
            conn.execute('UPDATE user_profile SET wallet_balance = ROUND(wallet_balance + ?, 2) WHERE id = 1', (amount,))
            conn.execute(
                "INSERT INTO notifications (title, category, content, sent_at, is_read, order_id, deleted) VALUES (?, '账户安全', ?, ?, 0, '', 0)",
                (f'携程钱包充值到账 ¥{amount:g}', f'您已成功向携程钱包充值 ¥{amount:g}，PC 与手机端预订立即可用余额抵扣。', now_str),
            )
            conn.commit()
            prof = conn.execute('SELECT wallet_balance, points, coupons_count FROM user_profile WHERE id = 1').fetchone()
            return jsonify({
                'ok': True,
                'amount': amount,
                'wallet_balance': float(prof['wallet_balance']),
                'points': int(prof['points']),
                'coupons_count': int(prof['coupons_count']),
            })
        finally:
            conn.close()

    @app.post('/api/wallet/coupon-claim')
    def api_wallet_coupon_claim():
        payload = request.get_json(silent=True) or request.form or {}
        coupon_name = str(payload.get('name') or '满300减30 酒店/门票通用券').strip()
        now_str = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
        conn = connect()
        try:
            conn.execute('UPDATE user_profile SET coupons_count = coupons_count + 1 WHERE id = 1')
            conn.execute(
                "INSERT INTO notifications (title, category, content, sent_at, is_read, order_id, deleted) VALUES (?, '活动优惠', ?, ?, 0, '', 0)",
                (f'领券成功：{coupon_name}', f'优惠券「{coupon_name}」已发放至您的携程账户，PC 与手机端下单均可自动抵扣。', now_str),
            )
            conn.commit()
            prof = conn.execute('SELECT wallet_balance, points, coupons_count FROM user_profile WHERE id = 1').fetchone()
            return jsonify({
                'ok': True,
                'coupon': coupon_name,
                'coupons_count': int(prof['coupons_count']),
            })
        finally:
            conn.close()
