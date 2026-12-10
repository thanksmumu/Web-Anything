from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from urllib.parse import urlencode

from flask import abort, jsonify, redirect, render_template, request

BASE = Path(__file__).resolve().parent

GIFT_CATEGORY_TABS = (
    {'value': '', 'label': '全部'},
    {'value': '电子卡', 'label': '电子卡'},
    {'value': '实体经典', 'label': '实体经典'},
    {'value': '联名主题', 'label': '联名主题'},
    {'value': '心意送礼', 'label': '心意送礼'},
    {'value': '企业采购', 'label': '企业采购'},
    {'value': '福袋卡', 'label': '礼品卡福袋'},
)


def _default_connect():
    conn = sqlite3.connect(BASE / 'instance.db')
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_tables(conn: sqlite3.Connection) -> None:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='gift_cards'"
    ).fetchone()
    need_seed = row is None
    if not need_seed:
        cnt = conn.execute('SELECT COUNT(*) FROM gift_cards').fetchone()[0]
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


def _hydrate_card(row) -> dict:
    card = dict(row)
    card['denominations'] = json.loads(card.get('denominations_json') or '[200, 500, 800, 1000]')
    return card


def install(app, connect=None):
    db_connect = connect if connect is not None else _default_connect

    @app.get('/gifts')
    def gift_home():
        raw_cat = (request.args.get('category') or '').strip()
        if raw_cat in ('全部', '热销榜'):
            raw_cat = ''
        elif raw_cat == '礼品卡福袋':
            raw_cat = '福袋卡'

        conn = db_connect()
        try:
            _ensure_tables(conn)
            all_cards = [
                _hydrate_card(r)
                for r in conn.execute('SELECT * FROM gift_cards ORDER BY sales_rank ASC, id ASC').fetchall()
            ]
            unread_count = _get_unread_count(conn)
        finally:
            conn.close()

        cards = [c for c in all_cards if not raw_cat or c['category'] == raw_cat]
        fudai_cards = [c for c in all_cards if c['category'] == '福袋卡']

        from account import get_session_state
        return render_template(
            'gift_home.html',
            page_title='携程礼品卡,商务馈赠,员工福利,活动奖品,节日送礼',
            session_state=get_session_state(db_connect),
            cards=cards,
            all_cards=all_cards,
            fudai_cards=fudai_cards,
            category_tabs=GIFT_CATEGORY_TABS,
            active_category=raw_cat,
            unread_count=unread_count,
        )

    @app.get('/api/gifts/cards')
    def api_gift_cards():
        cat = (request.args.get('category') or '').strip()
        if cat == '礼品卡福袋':
            cat = '福袋卡'
        conn = db_connect()
        try:
            _ensure_tables(conn)
            rows = conn.execute('SELECT * FROM gift_cards ORDER BY sales_rank ASC, id ASC').fetchall()
        finally:
            conn.close()
        cards = [_hydrate_card(r) for r in rows]
        if cat:
            cards = [c for c in cards if c['category'] == cat]
        return jsonify({'cards': cards, 'count': len(cards)})

    @app.get('/gifts/xcb')
    def gift_xcb():
        from account import get_session_state
        conn = db_connect()
        try:
            _ensure_tables(conn)
            all_cards = [_hydrate_card(r) for r in conn.execute('SELECT * FROM gift_cards ORDER BY sales_rank ASC, id ASC').fetchall()]
        finally:
            conn.close()
        return render_template(
            'gift_subchannel.html',
            sub_mode='xcb',
            page_title='携程礼品卡福袋 - 储值赠礼金',
            session_state=get_session_state(db_connect),
            cards=all_cards,
            fudai_cards=[c for c in all_cards if c['category'] == '福袋卡'],
        )

    @app.get('/gifts/wechat')
    def gift_wechat():
        from account import get_session_state
        conn = db_connect()
        try:
            _ensure_tables(conn)
            all_cards = [_hydrate_card(r) for r in conn.execute('SELECT * FROM gift_cards ORDER BY sales_rank ASC, id ASC').fetchall()]
        finally:
            conn.close()
        return render_template(
            'gift_subchannel.html',
            sub_mode='wechat',
            page_title='携程礼品卡 - 心意送礼',
            session_state=get_session_state(db_connect),
            cards=all_cards,
            fudai_cards=[c for c in all_cards if c['category'] == '福袋卡'],
        )

    @app.get('/gifts/virtual/<card_id>')
    @app.get('/gifts/physical/<card_id>')
    def gift_detail(card_id: str):
        if request.args.get('state') == 'error':
            return render_template('capture-gift-error.html')

        conn = db_connect()
        try:
            _ensure_tables(conn)
            row = conn.execute('SELECT * FROM gift_cards WHERE id = ?', (card_id,)).fetchone()
            if not row and request.path.startswith('/gifts/physical/'):
                row = conn.execute("SELECT * FROM gift_cards WHERE category = '实体经典' ORDER BY sales_rank ASC LIMIT 1").fetchone()
            if not row:
                abort(404)
            card = _hydrate_card(row)
            rec_rows = conn.execute(
                'SELECT * FROM gift_cards WHERE id != ? ORDER BY sales_rank ASC LIMIT 4',
                (card_id,),
            ).fetchall()
            recommended = [_hydrate_card(r) for r in rec_rows]
            profile_row = conn.execute('SELECT * FROM user_profile WHERE id = 1').fetchone()
            profile = dict(profile_row) if profile_row else {}
            unread_count = _get_unread_count(conn)
        finally:
            conn.close()

        return render_template(
            'gift_detail.html',
            card=card,
            recommended=recommended,
            profile=profile,
            unread_count=unread_count,
            error_msg=request.args.get('error', ''),
        )

    @app.post('/gifts/create-order')
    def gift_create_order():
        card_id = (request.form.get('card_id') or '471').strip()
        delivery_mode = (request.form.get('delivery_mode') or '电子卡-获取券密').strip()
        recipient_name = (request.form.get('recipient_name') or '').strip()
        recipient_phone = (request.form.get('recipient_phone') or '').strip()
        shipping_address = (request.form.get('shipping_address') or '').strip()
        blessing = (request.form.get('blessing') or '').strip()
        items_raw = (request.form.get('items_json') or '[]').strip()

        def _bounce(msg: str):
            return redirect(f'/gifts/virtual/{card_id}?' + urlencode({'error': msg}))

        if len(recipient_name) < 2:
            return _bounce('请填写有效的收件人姓名（不少于2个字符）')
        if not re.fullmatch(r'1\d{10}', recipient_phone):
            return _bounce('请输入有效的11位中国大陆接收手机号')
        is_physical = '实体' in delivery_mode
        if is_physical and len(shipping_address) < 4:
            return _bounce('选择实体卡快递配送时，请填写完整的收货地址')

        try:
            raw_items = json.loads(items_raw)
        except (TypeError, ValueError):
            raw_items = []
        if not isinstance(raw_items, list):
            raw_items = []

        conn = db_connect()
        try:
            _ensure_tables(conn)
            row = conn.execute('SELECT * FROM gift_cards WHERE id = ?', (card_id,)).fetchone()
            if not row:
                abort(404)
            card = _hydrate_card(row)

            allowed_presets = set(int(x) for x in card['denominations'])
            cmin = int(card['custom_min'])
            cmax = int(card['custom_max'])
            allow_custom = bool(card['allow_custom'])

            parsed_items: list[dict] = []
            for entry in raw_items:
                if not isinstance(entry, dict):
                    continue
                try:
                    face = int(entry.get('face', 0))
                    qty = int(entry.get('qty', 0))
                except (TypeError, ValueError):
                    continue
                if qty < 1 or qty > 999:
                    continue
                if face in allowed_presets or (allow_custom and cmin <= face <= cmax):
                    parsed_items.append({'face': face, 'qty': qty})

            if not parsed_items:
                return _bounce('请至少选择1张有效面额的礼品卡后再提交购买')

            total_amount = sum(item['face'] * item['qty'] for item in parsed_items)
            total_qty = sum(item['qty'] for item in parsed_items)
            items_summary = '、'.join(f"¥{it['face']}×{it['qty']}张" for it in parsed_items)

            order_status = '待出行' if is_physical else '已完成'
            if is_physical:
                timeline = (
                    f"2026-11-04 10:30 创建礼品卡订单（{card['title']}，{items_summary}）"
                    f"|2026-11-04 10:30 支付成功 ¥{total_amount:g}，顺丰礼盒备货待发出"
                )
            else:
                timeline = (
                    f"2026-11-04 10:30 创建电子礼品卡订单（{card['title']}，{items_summary}）"
                    f"|2026-11-04 10:30 支付成功 ¥{total_amount:g}，电子卡券密已短信发放至 {recipient_phone}"
                )

            subtitle = f"{card['scope']}{card['card_type']} · {items_summary} · 收件人 {recipient_name}"
            meta = {
                'card_id': card['id'],
                'card_title': card['title'],
                'card_type': card['card_type'],
                'scope': card['scope'],
                'delivery_mode': delivery_mode,
                'items': parsed_items,
                'items_summary': items_summary,
                'total_qty': total_qty,
                'recipient_name': recipient_name,
                'phone': recipient_phone,
                'shipping_address': shipping_address,
                'blessing': blessing,
                'service': f"{card['title']}（{card['scope']}）",
                'seat': items_summary,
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
                    'gift',
                    '携程礼品卡',
                    card['title'],
                    '2026-11-04',
                    recipient_name,
                    float(total_amount),
                    order_status,
                    timeline,
                    '2026-11-04 10:30',
                    card['title'],
                    subtitle,
                    json.dumps(meta, ensure_ascii=False),
                ),
            )
            conn.execute(
                '''
                INSERT INTO booking_details (order_id, service, seat, phone, document, trip, return_date)
                VALUES (?,?,?,?,?,?,?)
                ''',
                (ident, f"{card['title']}（{card['scope']}）", items_summary, recipient_phone, '', 'gift', ''),
            )
            bless_note = f" 祝福语：“{blessing[:36]}”。" if blessing else ''
            dispatch_note = (
                f"实体礼盒将寄送至 {shipping_address}。"
                if is_physical
                else f"电子卡券密已发送至接收手机 {recipient_phone}，可立即绑定使用。"
            )
            conn.execute(
                '''
                INSERT INTO notifications (title, category, content, sent_at, is_read, order_id, deleted)
                VALUES (?,?,?,?,0,?,0)
                ''',
                (
                    f"礼品卡购买成功：{card['title']}（¥{total_amount:g}）",
                    '订单提醒',
                    f"尊敬的黄金贵宾，您的礼品卡订单 {ident} 已完成支付！所购卡片：{card['title']}（{items_summary}），实付 ¥{total_amount:g}，收件人：{recipient_name}。{dispatch_note}{bless_note}",
                    '2026-11-04 10:30',
                    ident,
                ),
            )
            conn.commit()
        finally:
            conn.close()

        return redirect('/orders/' + ident)
