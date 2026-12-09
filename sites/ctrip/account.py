from __future__ import annotations

import csv
import datetime
import io
import json
import re
from urllib.parse import urlparse

from flask import Response, abort, jsonify, redirect, render_template, request, session

TODAY = datetime.date(2026, 11, 4)

ORDER_KIND_LABELS = {
    'train': '火车票',
    'flight': '机票',
    'hotel': '酒店',
    'vacation': '旅游度假',
    'gift': '礼品卡',
    'ticket': '门票·玩乐',
    'car': '用车·租车',
    'bus': '汽车票',
    'ferry': '船票·游船',
}


def mask_phone(phone: str) -> str:
    raw = (phone or '').strip()
    if len(raw) == 11 and raw.isdigit():
        return raw[:3] + '****' + raw[7:]
    return raw


def mask_id_number(doc: str) -> str:
    raw = (doc or '').strip()
    if len(raw) >= 12:
        return raw[:4] + '*' * (len(raw) - 8) + raw[-4:]
    return raw


def get_session_state(connect):
    conn = connect()
    try:
        profile_row = conn.execute('SELECT * FROM user_profile WHERE id = 1').fetchone()
        unread = conn.execute(
            'SELECT COUNT(*) FROM notifications WHERE deleted = 0 AND is_read = 0'
        ).fetchone()[0]
    finally:
        conn.close()

    signed_in = not bool(session.get('signed_out', False))
    profile = dict(profile_row) if profile_row else {
        'display_name': '尊敬的黄金贵宾',
        'nickname': '旅途星辰',
        'real_name': '林小雨',
        'gender': '女',
        'birthday': '1994-06-18',
        'phone': '13800138026',
        'email': 'linxiaoyu@mail.cn',
        'member_level': '黄金贵宾',
        'points': 3680,
        'wallet_balance': 260.0,
        'coupons_count': 5,
        'avatar': '/assets/hotels/a7c43f81c4478e3125047b19.jpg',
    }
    profile['masked_phone'] = mask_phone(profile.get('phone', ''))
    return {
        'signed_in': signed_in,
        'display_name': profile['display_name'] if signed_in else '',
        'unread_count': int(unread) if signed_in else 0,
        'profile': profile if signed_in else None,
    }


def _safe_next(raw: str, fallback: str = '/my/home') -> str:
    val = (raw or '').strip()
    if not val:
        return fallback
    parsed = urlparse(val)
    if not parsed.scheme and not parsed.netloc and val.startswith('/') and not val.startswith('//'):
        return val
    return fallback


def _enrich_order(row, detail_row=None) -> dict:
    item = dict(row)
    try:
        meta = json.loads(item.get('meta_json') or '{}')
    except (TypeError, ValueError):
        meta = {}
    if detail_row:
        d = dict(detail_row)
        for key in ('service', 'seat', 'phone', 'document', 'trip', 'return_date'):
            if d.get(key) and not meta.get(key):
                meta[key] = d[key]
    item['meta'] = meta
    item['kind_label'] = ORDER_KIND_LABELS.get(item.get('kind', ''), '旅行订单')
    if not item.get('title'):
        if item.get('kind') == 'hotel':
            item['title'] = item['destination']
        else:
            svc = meta.get('service', '')
            item['title'] = f"{item['origin']} → {item['destination']}" + (f" {svc}" if svc else '')
    if not item.get('subtitle'):
        if item.get('kind') == 'hotel':
            rname = meta.get('room_name', '标准房型')
            ci = meta.get('checkin', item['travel_date'])
            co = meta.get('checkout', '')
            item['subtitle'] = f"{rname} · {meta.get('rooms', 1)}间{meta.get('nights', 1)}晚" + (
                f" ({ci} 至 {co})" if co else ''
            )
        else:
            parts = [p for p in (meta.get('carrier'), meta.get('service'), meta.get('seat')) if p]
            item['subtitle'] = ' · '.join(parts) or f"{item['origin']} → {item['destination']}"
    item['timeline_list'] = [ev for ev in (item.get('timeline') or '').split('|') if ev.strip()]
    return item


def _parse_date_prefix(text: str) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat((text or '')[:10])
    except ValueError:
        return None


def install(app, connect):
    @app.get('/api/session')
    def api_session():
        return jsonify(get_session_state(connect))

    @app.route('/signin', methods=['GET', 'POST'])
    def signin():
        next_url = _safe_next(request.values.get('next', ''), '/my/home')
        if request.method == 'GET':
            return render_template(
                'capture-train-auth-boundary.html',
                next_url=next_url,
                error_message='',
                prefill_account='',
            )

        payload = request.get_json(silent=True)
        is_json = payload is not None
        data = payload if is_json else request.form
        mode = (data.get('mode') or 'password').strip()
        next_target = _safe_next(data.get('next', ''), '/my/home')

        error = ''
        account_label = ''
        if mode == 'sms':
            phone = (data.get('phone') or '').strip()
            code = (data.get('code') or '').strip()
            if not re.fullmatch(r'1\d{10}', phone):
                error = '请输入有效的11位中国大陆手机号'
            elif not re.fullmatch(r'\d{4,6}', code):
                error = '请输入4-6位短信验证码'
            else:
                account_label = phone
        else:
            account = (data.get('account') or '').strip()
            password = (data.get('password') or '').strip()
            if not account:
                error = '请输入国内手机号、用户名或邮箱'
            elif len(password) < 4:
                error = '登录密码长度不能少于4位'
            else:
                account_label = account

        if error:
            if is_json:
                return jsonify({'ok': False, 'error': error}), 400
            return render_template(
                'capture-train-auth-boundary.html',
                next_url=next_target,
                error_message=error,
                prefill_account=(data.get('account') or data.get('phone') or '').strip(),
            ), 400

        session['signed_out'] = False
        session['signed_in'] = True
        session['account_login'] = account_label
        if is_json:
            return jsonify({'ok': True, 'redirect': next_target, 'session': get_session_state(connect)})
        return redirect(next_target)

    @app.post('/signout')
    def signout():
        session['signed_out'] = True
        session.pop('signed_in', None)
        session.pop('account_login', None)
        if request.is_json:
            return jsonify({'ok': True, 'signed_in': False})
        return redirect('/')

    @app.get('/my/home')
    def my_home():
        state = get_session_state(connect)
        conn = connect()
        try:
            order_rows = conn.execute(
                'SELECT * FROM orders WHERE deleted = 0 ORDER BY created_at DESC, id DESC LIMIT 4'
            ).fetchall()
            detail_map = {
                r['order_id']: r
                for r in conn.execute('SELECT * FROM booking_details').fetchall()
            }
            favs = [dict(r) for r in conn.execute('SELECT * FROM favorites ORDER BY id DESC LIMIT 4').fetchall()]
            passengers = [dict(r) for r in conn.execute('SELECT * FROM frequent_passengers ORDER BY is_default DESC, id ASC LIMIT 4').fetchall()]
            notes = [dict(r) for r in conn.execute('SELECT * FROM notifications WHERE deleted = 0 ORDER BY sent_at DESC, id DESC LIMIT 3').fetchall()]
            total_orders = conn.execute('SELECT COUNT(*) FROM orders WHERE deleted = 0').fetchone()[0]
            upcoming_orders = conn.execute("SELECT COUNT(*) FROM orders WHERE deleted = 0 AND status = '待出行'").fetchone()[0]
        finally:
            conn.close()

        orders_list = [_enrich_order(r, detail_map.get(r['id'])) for r in order_rows]
        for p in passengers:
            p['masked_id'] = mask_id_number(p['id_number'])
            p['masked_phone'] = mask_phone(p['phone'])

        return render_template(
            'account_home.html',
            page_title='我的携程-携程旅行网',
            active_section='home',
            session_state=state,
            orders=orders_list,
            favorites=favs,
            passengers=passengers,
            recent_notes=notes,
            total_orders=total_orders,
            upcoming_orders=upcoming_orders,
        )

    @app.get('/orders')
    def orders():
        state = get_session_state(connect)
        q = request.args.get('q', '').strip()
        status = request.args.get('status', '').strip()
        order_type = request.args.get('type', '').strip()
        tab = request.args.get('tab', '').strip()
        order_id_filter = request.args.get('order_id', '').strip()
        passenger_filter = request.args.get('passenger', '').strip()
        date_from = request.args.get('date_from', '').strip()
        date_to = request.args.get('date_to', '').strip()
        phone_lookup = request.args.get('phone', '').strip()

        if tab == 'upcoming' and not status:
            status = '待出行'
        elif tab == 'unpaid' and not status:
            status = '待支付'
        elif tab == 'review' and not status:
            status = '已完成'

        conn = connect()
        try:
            raw_rows = conn.execute(
                'SELECT * FROM orders WHERE deleted = 0 ORDER BY created_at DESC, id DESC'
            ).fetchall()
            detail_map = {
                r['order_id']: r
                for r in conn.execute('SELECT * FROM booking_details').fetchall()
            }
        finally:
            conn.close()

        all_orders = [_enrich_order(r, detail_map.get(r['id'])) for r in raw_rows]
        counts = {
            'all': len(all_orders),
            'upcoming': sum(1 for o in all_orders if o['status'] == '待出行'),
            'unpaid': sum(1 for o in all_orders if o['status'] == '待支付'),
            'review': sum(1 for o in all_orders if o['status'] == '已完成'),
        }

        filtered = []
        for o in all_orders:
            if order_type and order_type != 'all' and o['kind'] != order_type:
                continue
            if status and o['status'] != status:
                continue
            if order_id_filter and order_id_filter.lower() not in o['id'].lower():
                continue
            if passenger_filter and passenger_filter.lower() not in o['passenger'].lower():
                continue
            if phone_lookup:
                order_phone = str(o['meta'].get('phone', ''))
                if phone_lookup not in order_phone:
                    continue
            if date_from and (o.get('created_at', '')[:10] < date_from):
                continue
            if date_to and (o.get('created_at', '')[:10] > date_to):
                continue
            if q:
                haystack = ' '.join([
                    o['id'], o['origin'], o['destination'], o['passenger'],
                    o['title'], o['subtitle'], o['kind_label'],
                ]).lower()
                if q.lower() not in haystack:
                    continue
            filtered.append(o)

        return render_template(
            'account_orders.html',
            page_title='订单中心-携程旅行网',
            active_section='orders',
            session_state=state,
            orders=filtered,
            counts=counts,
            filters={
                'q': q,
                'status': status,
                'type': order_type,
                'tab': tab,
                'order_id': order_id_filter,
                'passenger': passenger_filter,
                'date_from': date_from,
                'date_to': date_to,
                'phone': phone_lookup,
            },
        )

    @app.get('/orders/export')
    def orders_export():
        fmt = request.args.get('format', 'csv').lower()
        selected_ids = [x.strip() for x in request.args.get('ids', '').split(',') if x.strip()]
        conn = connect()
        try:
            raw_rows = conn.execute(
                'SELECT * FROM orders WHERE deleted = 0 ORDER BY created_at DESC, id DESC'
            ).fetchall()
            detail_map = {r['order_id']: r for r in conn.execute('SELECT * FROM booking_details').fetchall()}
        finally:
            conn.close()
        items = [_enrich_order(r, detail_map.get(r['id'])) for r in raw_rows]
        if selected_ids:
            id_set = set(selected_ids)
            items = [o for o in items if o['id'] in id_set]
        if fmt == 'json':
            return Response(
                json.dumps(items, ensure_ascii=False, indent=2),
                mimetype='application/json; charset=utf-8',
                headers={'Content-Disposition': 'attachment; filename="ctrip-orders.json"'},
            )
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(['订单号', '订单类型', '行程/产品', '出行/入住日期', '旅客/住客', '金额(元)', '状态', '预订时间'])
        for o in items:
            writer.writerow([
                o['id'], o['kind_label'], o['title'], o['travel_date'],
                o['passenger'], f"{o['total']:g}", o['status'], o.get('created_at', ''),
            ])
        return Response(
            '\ufeff' + buf.getvalue(),
            mimetype='text/csv; charset=utf-8',
            headers={'Content-Disposition': 'attachment; filename="ctrip-orders.csv"'},
        )

    def _get_order_or_404(ident: str):
        conn = connect()
        try:
            row = conn.execute('SELECT * FROM orders WHERE id = ? AND deleted = 0', (ident,)).fetchone()
            detail = conn.execute('SELECT * FROM booking_details WHERE order_id = ?', (ident,)).fetchone() if row else None
        finally:
            conn.close()
        if not row:
            abort(404)
        return _enrich_order(row, detail)

    @app.get('/orders/<ident>')
    def order_detail(ident):
        state = get_session_state(connect)
        order = _get_order_or_404(ident)
        return render_template(
            'account_order_detail.html',
            page_title=f"订单详情 {ident} - 订单中心-携程旅行网",
            active_section='orders',
            session_state=state,
            order=order,
        )

    @app.get('/orders/<ident>/refund')
    def refund_preview(ident):
        state = get_session_state(connect)
        order = _get_order_or_404(ident)
        if order['status'] != '待出行':
            return render_template(
                'account_order_detail.html',
                page_title=f"订单详情 {ident} - 订单中心-携程旅行网",
                active_section='orders',
                session_state=state,
                order=order,
                error_banner='当前订单状态不符合取消或退订条件。',
            ), 409
        fee = 0 if order['kind'] in ('hotel', 'ticket', 'car') else 20
        refund_amount = max(order['total'] - fee, 0)
        return render_template(
            'account_order_refund.html',
            page_title=f"退订确认 {ident} - 订单中心-携程旅行网",
            active_section='orders',
            session_state=state,
            order=order,
            fee=fee,
            refund_amount=refund_amount,
        )

    def _transition_order(ident: str, expected: str, next_state: str, event_text: str, notify_title: str = '', notify_body: str = ''):
        conn = connect()
        try:
            cursor = conn.execute(
                'UPDATE orders SET status = ?, timeline = timeline || ? WHERE id = ? AND status = ? AND deleted = 0',
                (next_state, '|' + event_text, ident, expected),
            )
            changed = cursor.rowcount
            if changed and notify_title:
                conn.execute(
                    'INSERT INTO notifications (title, category, content, sent_at, is_read, order_id, deleted) VALUES (?,?,?,?,0,?,0)',
                    (notify_title, '订单提醒', notify_body, '2026-11-04 09:05', ident),
                )
            conn.commit()
        finally:
            conn.close()
        if not changed:
            _get_order_or_404(ident)
            return redirect('/orders/' + ident), 409
        return redirect('/orders/' + ident)

    @app.post('/orders/<ident>/cancel')
    def cancel_order(ident):
        if request.form.get('confirm') != 'yes':
            return redirect('/orders/' + ident + '/refund')
        order = _get_order_or_404(ident)
        fee = 0 if order['kind'] in ('hotel', 'ticket', 'car') else 20
        fee_note = '免费取消' if fee == 0 else f'退票手续费 ¥{fee}'
        return _transition_order(
            ident,
            '待出行',
            '已取消',
            f'2026-11-04 09:02 确认取消订单（{fee_note}）',
            f'订单取消通知：{order["title"]}（{ident}）',
            f'您的订单 {ident}（{order["title"]}）已成功取消，{fee_note}，请点击处理退款或查看退款进度。',
        )

    @app.post('/orders/<ident>/refund-start')
    def refund_start(ident):
        return _transition_order(ident, '已取消', '退款中', '2026-11-04 09:03 退款申请已提交，银行原路退回处理中')

    @app.post('/orders/<ident>/refund-complete')
    def refund_complete(ident):
        order = _get_order_or_404(ident)
        fee = 0 if order['kind'] in ('hotel', 'ticket', 'car') else 20
        refund_amount = max(order['total'] - fee, 0)
        resp = _transition_order(
            ident,
            '退款中',
            '已退款',
            f'2026-11-04 09:04 退款完成，已原路退回 ¥{refund_amount:g}',
            f'退款到账通知：订单 {ident} 已退款 ¥{refund_amount:g}',
            f'您的订单 {ident}（{order["title"]}）退款 ¥{refund_amount:g} 已完成原路退回，请注意查收账户明细。',
        )
        if not isinstance(resp, tuple) and refund_amount > 0:
            conn = connect()
            try:
                conn.execute(
                    'UPDATE user_profile SET wallet_balance = ROUND(wallet_balance + ?, 2) WHERE id = 1',
                    (refund_amount,),
                )
                conn.commit()
            finally:
                conn.close()
        return resp

    @app.post('/orders/<ident>/delete')
    def delete_order(ident):
        conn = connect()
        try:
            conn.execute('UPDATE orders SET deleted = 1 WHERE id = ?', (ident,))
            conn.commit()
        finally:
            conn.close()
        if request.is_json:
            return jsonify({'ok': True, 'id': ident})
        return redirect('/orders')

    @app.get('/my/messages')
    def my_messages():
        state = get_session_state(connect)
        date_range = request.args.get('range', 'all').strip()
        q = request.args.get('q', '').strip()

        conn = connect()
        try:
            all_rows = [
                dict(r)
                for r in conn.execute(
                    'SELECT * FROM notifications WHERE deleted = 0 ORDER BY sent_at DESC, id DESC'
                ).fetchall()
            ]
        finally:
            conn.close()

        total_count = len(all_rows)
        unread_count = sum(1 for r in all_rows if not r['is_read'])

        filtered = []
        for item in all_rows:
            if q and q.lower() not in (item['title'] + ' ' + item['content'] + ' ' + item['category']).lower():
                continue
            d = _parse_date_prefix(item['sent_at'])
            if d and date_range != 'all':
                age_days = (TODAY - d).days
                if date_range == '7d' and age_days > 7:
                    continue
                if date_range == '30d' and age_days > 30:
                    continue
                if date_range == '90d' and age_days > 90:
                    continue
                if date_range == '90d_plus' and age_days <= 90:
                    continue
            filtered.append(item)

        return render_template(
            'account_messages.html',
            page_title='消息提醒-携程旅行网',
            active_section='messages',
            session_state=state,
            messages=filtered,
            total_count=total_count,
            unread_count=unread_count,
            filters={'range': date_range, 'q': q},
        )

    @app.post('/api/messages/<int:msg_id>/read')
    def api_message_read(msg_id):
        conn = connect()
        try:
            conn.execute('UPDATE notifications SET is_read = 1 WHERE id = ? AND deleted = 0', (msg_id,))
            unread = conn.execute('SELECT COUNT(*) FROM notifications WHERE deleted = 0 AND is_read = 0').fetchone()[0]
            conn.commit()
        finally:
            conn.close()
        return jsonify({'ok': True, 'id': msg_id, 'unread_count': int(unread)})

    @app.post('/api/messages/read-all')
    def api_messages_read_all():
        conn = connect()
        try:
            conn.execute('UPDATE notifications SET is_read = 1 WHERE deleted = 0')
            conn.commit()
        finally:
            conn.close()
        if request.is_json:
            return jsonify({'ok': True, 'unread_count': 0})
        return redirect('/my/messages')

    @app.post('/api/messages/<int:msg_id>/delete')
    def api_message_delete(msg_id):
        conn = connect()
        try:
            conn.execute('UPDATE notifications SET deleted = 1 WHERE id = ?', (msg_id,))
            unread = conn.execute('SELECT COUNT(*) FROM notifications WHERE deleted = 0 AND is_read = 0').fetchone()[0]
            conn.commit()
        finally:
            conn.close()
        if request.is_json:
            return jsonify({'ok': True, 'id': msg_id, 'unread_count': int(unread)})
        return redirect('/my/messages')

    @app.post('/api/messages/delete-batch')
    def api_messages_delete_batch():
        payload = request.get_json(silent=True)
        if payload and isinstance(payload.get('ids'), list):
            ids = [int(x) for x in payload['ids'] if str(x).isdigit()]
        else:
            ids = [int(x) for x in request.form.getlist('ids') if str(x).isdigit()]
        if ids:
            conn = connect()
            try:
                placeholders = ','.join('?' for _ in ids)
                conn.execute(f'UPDATE notifications SET deleted = 1 WHERE id IN ({placeholders})', ids)
                conn.commit()
            finally:
                conn.close()
        if request.is_json:
            return jsonify({'ok': True, 'deleted': ids})
        return redirect('/my/messages')

    @app.route('/my/profile', methods=['GET', 'POST'])
    def my_profile():
        notice_msg = ''
        error_msg = ''
        if request.method == 'POST':
            nickname = (request.form.get('nickname') or '').strip()
            real_name = (request.form.get('real_name') or '').strip()
            gender = (request.form.get('gender') or '女').strip()
            birthday = (request.form.get('birthday') or '').strip()
            phone = (request.form.get('phone') or '').strip()
            email = (request.form.get('email') or '').strip()
            if not nickname or not real_name:
                error_msg = '昵称和姓名不能为空'
            elif phone and not re.fullmatch(r'1\d{10}', phone):
                error_msg = '请输入有效的11位手机号'
            else:
                conn = connect()
                try:
                    conn.execute(
                        'UPDATE user_profile SET nickname = ?, real_name = ?, gender = ?, birthday = ?, phone = ?, email = ? WHERE id = 1',
                        (nickname[:30], real_name[:30], gender[:4], birthday[:10], phone or '13800138026', email[:80]),
                    )
                    conn.commit()
                finally:
                    conn.close()
                notice_msg = '个人信息已保存'

        state = get_session_state(connect)
        conn = connect()
        try:
            profile = dict(conn.execute('SELECT * FROM user_profile WHERE id = 1').fetchone())
        finally:
            conn.close()
        profile['masked_phone'] = mask_phone(profile['phone'])
        return render_template(
            'account_profile.html',
            page_title='我的信息-携程旅行网',
            active_section='profile',
            session_state=state,
            profile=profile,
            notice_msg=notice_msg,
            error_msg=error_msg,
        )

    @app.route('/my/passengers', methods=['GET', 'POST'])
    def my_passengers():
        error_msg = ''
        notice_msg = ''
        if request.method == 'POST':
            name = (request.form.get('name') or '').strip()
            id_type = (request.form.get('id_type') or '身份证').strip()
            id_number = (request.form.get('id_number') or '').strip().upper()
            phone = (request.form.get('phone') or '').strip()
            is_default = 1 if request.form.get('is_default') in ('1', 'yes', 'on') else 0
            if not name or len(name) < 2:
                error_msg = '请输入有效的旅客姓名（至少2个字符）'
            elif not id_number or len(id_number) < 6:
                error_msg = '请输入有效的证件号码'
            elif not re.fullmatch(r'1\d{10}', phone):
                error_msg = '请输入有效的11位手机号'
            else:
                conn = connect()
                try:
                    if is_default:
                        conn.execute('UPDATE frequent_passengers SET is_default = 0')
                    conn.execute(
                        'INSERT INTO frequent_passengers (name, id_type, id_number, phone, is_default) VALUES (?,?,?,?,?)',
                        (name[:30], id_type[:20], id_number[:30], phone, is_default),
                    )
                    conn.commit()
                finally:
                    conn.close()
                notice_msg = f'已新增常用旅客：{name}'

        state = get_session_state(connect)
        conn = connect()
        try:
            rows = [dict(r) for r in conn.execute('SELECT * FROM frequent_passengers ORDER BY is_default DESC, id ASC').fetchall()]
        finally:
            conn.close()
        for r in rows:
            r['masked_id'] = mask_id_number(r['id_number'])
            r['masked_phone'] = mask_phone(r['phone'])
        return render_template(
            'account_passengers.html',
            page_title='常用旅客信息-携程旅行网',
            active_section='passengers',
            session_state=state,
            passengers=rows,
            notice_msg=notice_msg,
            error_msg=error_msg,
        )

    @app.post('/my/passengers/<int:pid>/edit')
    def edit_passenger(pid):
        name = (request.form.get('name') or '').strip()
        id_type = (request.form.get('id_type') or '身份证').strip()
        id_number = (request.form.get('id_number') or '').strip().upper()
        phone = (request.form.get('phone') or '').strip()
        is_default = 1 if request.form.get('is_default') in ('1', 'yes', 'on') else 0
        if name and id_number and re.fullmatch(r'1\d{10}', phone):
            conn = connect()
            try:
                if is_default:
                    conn.execute('UPDATE frequent_passengers SET is_default = 0')
                conn.execute(
                    'UPDATE frequent_passengers SET name=?, id_type=?, id_number=?, phone=?, is_default=? WHERE id=?',
                    (name[:30], id_type[:20], id_number[:30], phone, is_default, pid),
                )
                conn.commit()
            finally:
                conn.close()
        return redirect('/my/passengers')

    @app.post('/my/passengers/<int:pid>/delete')
    def delete_passenger(pid):
        conn = connect()
        try:
            conn.execute('DELETE FROM frequent_passengers WHERE id = ?', (pid,))
            conn.commit()
        finally:
            conn.close()
        return redirect('/my/passengers')

    @app.get('/api/passengers')
    def api_passengers():
        conn = connect()
        try:
            rows = [dict(r) for r in conn.execute('SELECT * FROM frequent_passengers ORDER BY is_default DESC, id ASC').fetchall()]
        finally:
            conn.close()
        return jsonify({'passengers': rows})

    @app.get('/my/favorites')
    def my_favorites():
        state = get_session_state(connect)
        conn = connect()
        try:
            items = [dict(r) for r in conn.execute('SELECT * FROM favorites ORDER BY id DESC').fetchall()]
        finally:
            conn.close()
        return render_template(
            'account_favorites.html',
            page_title='我的收藏-携程旅行网',
            active_section='favorites',
            session_state=state,
            favorites=items,
        )

    @app.get('/api/favorites')
    def api_favorites():
        conn = connect()
        try:
            items = [dict(r) for r in conn.execute('SELECT * FROM favorites ORDER BY id DESC').fetchall()]
        finally:
            conn.close()
        return jsonify({'favorites': items})

    @app.post('/api/favorites/toggle')
    def api_favorites_toggle():
        payload = request.get_json(silent=True) or request.form
        item_type = (payload.get('item_type') or 'hotel').strip()
        item_id = str(payload.get('item_id') or '').strip()
        if not item_id:
            return jsonify({'ok': False, 'error': 'missing item_id'}), 400

        conn = connect()
        try:
            existing = conn.execute(
                'SELECT id FROM favorites WHERE item_type = ? AND item_id = ?',
                (item_type, item_id),
            ).fetchone()
            if existing:
                conn.execute('DELETE FROM favorites WHERE id = ?', (existing['id'],))
                favorited = False
            else:
                title = (payload.get('title') or '').strip()
                city = (payload.get('city') or '').strip()
                price = int(float(payload.get('price') or 0))
                score = float(payload.get('score') or 4.7)
                image = (payload.get('image') or '/assets/hotels/7a83cb136e38f94c6517d9ca.jpg').strip()
                url = (payload.get('url') or f'/hotels/{item_id}').strip()
                if item_type == 'hotel' and not title and item_id.isdigit():
                    hrow = conn.execute('SELECT * FROM hotels WHERE id = ?', (int(item_id),)).fetchone()
                    if hrow:
                        title = hrow['name']
                        city = hrow['city']
                        price = int(hrow['price'])
                        score = float(hrow['score'])
                        image = hrow['image']
                        url = f'/hotels/{hrow["id"]}'
                conn.execute(
                    'INSERT INTO favorites (item_type, item_id, title, city, price, score, image, url, created_at) VALUES (?,?,?,?,?,?,?,?,?)',
                    (item_type, item_id, title or f'酒店 {item_id}', city or '上海', price, score, image, url, '2026-11-04 09:05'),
                )
                favorited = True
            count = conn.execute('SELECT COUNT(*) FROM favorites').fetchone()[0]
            conn.commit()
        finally:
            conn.close()

        if request.is_json:
            return jsonify({'ok': True, 'favorited': favorited, 'item_id': item_id, 'count': int(count)})
        return redirect(request.referrer or '/my/favorites')
