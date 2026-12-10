from __future__ import annotations

import datetime
import json
import re
from pathlib import Path
from urllib.parse import urlencode

from flask import abort, jsonify, redirect, render_template, request
from markupsafe import escape

TODAY = datetime.date(2026, 11, 4)
SUPPORTED_CITIES = ('上海', '北京', '三亚', '杭州', '成都', '广州')


def _parse_stay_params(args) -> dict:
    raw_ci = (args.get('checkin') or '').strip()
    raw_co = (args.get('checkout') or '').strip()
    try:
        ci = datetime.date.fromisoformat(raw_ci)
        if ci < TODAY:
            ci = TODAY
    except ValueError:
        ci = TODAY
    try:
        co = datetime.date.fromisoformat(raw_co)
        if co <= ci or (co - ci).days > 31:
            co = ci + datetime.timedelta(days=1)
    except ValueError:
        co = ci + datetime.timedelta(days=1)

    def _int(val, default, lo, hi):
        try:
            n = int(val)
        except (TypeError, ValueError):
            return default
        return max(lo, min(hi, n))

    rooms = _int(args.get('rooms'), 1, 1, 10)
    adults = _int(args.get('adults'), max(rooms, 1), rooms, 20)
    children = _int(args.get('children'), 0, 0, 10)
    return {
        'checkin': ci.isoformat(),
        'checkout': co.isoformat(),
        'nights': (co - ci).days,
        'rooms': rooms,
        'adults': adults,
        'children': children,
        'guests': adults + children,
    }


def _query_hotels(connect, args) -> tuple[list[dict], dict]:
    destination = (args.get('destination') or '').strip()
    keyword = (args.get('keyword') or '').strip()
    starlist_raw = (args.get('starlist') or '').strip()
    stars = {int(x) for x in starlist_raw.split(',') if x.strip() in ('2', '3', '4', '5')}
    min_price = args.get('min_price', '').strip()
    max_price = args.get('max_price', '').strip()
    min_score = args.get('min_score', '').strip()
    min_reviews = args.get('min_reviews', '').strip()
    breakfast = args.get('breakfast', '').strip()
    free_cancel = args.get('free_cancel', '').strip()
    brand = args.get('brand', '').strip()
    district = args.get('district', '').strip()
    facility = args.get('facility', '').strip()
    tag = args.get('tag', '').strip()
    sort_key = args.get('sort', '0').strip()

    conn = connect()
    try:
        all_rows = [dict(r) for r in conn.execute('SELECT * FROM hotels ORDER BY id').fetchall()]
        room_map: dict[int, dict] = {}
        for rr in conn.execute('SELECT * FROM hotel_rooms ORDER BY hotel_id, price ASC').fetchall():
            hid = rr['hotel_id']
            if hid not in room_map:
                room_map[hid] = dict(rr)
    finally:
        conn.close()

    # Determine city filter cleanly
    matched_city = ''
    if destination:
        for city in SUPPORTED_CITIES:
            if city in destination or destination in city:
                matched_city = city
                break
    elif not keyword:
        matched_city = '上海'

    filtered = []
    for h in all_rows:
        if matched_city:
            if h['city'] != matched_city:
                continue
        elif destination:
            dest_l = destination.lower()
            if dest_l not in (h['city'] + h['name'] + h['district'] + h['address'] + h['brand']).lower():
                continue

        if keyword:
            kw_l = keyword.lower()
            hay = ' '.join([
                h['name'], h['city'], h['district'], h['address'],
                h['brand'], h['tags'], h['facilities'], h['description'],
            ]).lower()
            if kw_l not in hay:
                continue

        if stars and max(2, int(h['star'])) not in stars:
            continue
        if min_price.isdigit() and int(h['price']) < int(min_price):
            continue
        if max_price.isdigit() and int(h['price']) > int(max_price):
            continue
        if min_score:
            try:
                if float(h['score']) < float(min_score):
                    continue
            except ValueError:
                pass
        if min_reviews.isdigit() and int(h['review_count']) < int(min_reviews):
            continue
        if breakfast in ('1', 'true', 'yes') and not h['breakfast']:
            continue
        if free_cancel in ('1', 'true', 'yes') and not h['free_cancel']:
            continue
        if brand and brand.lower() not in (h['brand'] + ' ' + h['name']).lower():
            continue
        if district and district.lower() not in (h['district'] + ' ' + h['address']).lower():
            continue
        if facility and facility.lower() not in (h['facilities'] + ' ' + h['tags']).lower():
            continue
        if tag and tag.lower() not in (h['tags'] + ' ' + h['badge'] + ' ' + h['brand']).lower():
            continue

        h['gallery'] = json.loads(h['gallery_json']) if h.get('gallery_json') else [h['image']]
        h['default_room'] = room_map.get(h['id'], {})
        filtered.append(h)

    if sort_key in ('1', 'score_desc'):
        filtered.sort(key=lambda x: (-float(x['score']), -int(x['review_count'])))
    elif sort_key in ('2', 'price_asc'):
        filtered.sort(key=lambda x: (int(x['price']), -float(x['score'])))
    elif sort_key in ('4', 'star_desc'):
        filtered.sort(key=lambda x: (-int(x['star']), -float(x['score'])))
    elif sort_key in ('5', 'price_desc'):
        filtered.sort(key=lambda x: (-int(x['price']), -float(x['score'])))
    else:
        filtered.sort(key=lambda x: (0 if x['detail_captured'] else 1, -float(x['score']), int(x['price'])))

    meta = {
        'destination': matched_city or destination or '上海',
        'keyword': keyword,
        'count': len(filtered),
        'sort': sort_key,
    }
    return filtered, meta


def _render_hotel_card_html(h: dict, stay_qs: str) -> str:
    detail_url = f"/hotels/{h['id']}" + (f"?{stay_qs}" if stay_qs else '')
    gallery = h.get('gallery') or [h['image']]
    # Pad gallery for smooth carousel
    slides = [gallery[-1]] + gallery[:5] + [gallery[0]]
    imgs_html = ''.join(
        f'<div style="width:236px;height:100%" class="m-lazyImg multi-images-item">'
        f'<img class="m-lazyImg__img" style="width:236px;height:100%;object-fit:cover;object-position:center;background-color:#F0F2F5" src="{escape(src)}" alt="{escape(h["name"])}" aria-hidden="true"></div>'
        for src in slides
    )
    star_cls = 'ic_diamond' if h.get('star_type') == 'diamonds' else 'ic_diamond'
    star_icons = ''.join(
        f'<i aria-hidden="true" class="hotel_desktop_ctrip- ic {star_cls} star-icon"></i>'
        for _ in range(max(1, min(5, int(h['star']))))
    )
    orig_price = int(round(int(h['price']) * 1.15))
    discount = max(12, orig_price - int(h['price']))
    room_name = (h.get('default_room') or {}).get('name', '精选舒适大床房')
    bf_tag = '<div class="hotel-tag highlight-tag"><span class="hotel-tag-content">含早餐</span></div>' if h['breakfast'] else ''
    fc_tag = '<div class="hotel-tag highlight-tag"><span class="hotel-tag-content">免费取消</span></div>' if h['free_cancel'] else ''
    badge_html = f'<span class="ad-info" style="background:#eef6ff;color:#0070e0;padding:1px 6px;border-radius:3px;">{escape(h["badge"])}</span>' if h.get('badge') else ''
    return (
        f'<div class="list-item">'
        f'<div class="hotel-card" id="{h["id"]}" '
        f'data-city="{escape(h["city"])}" data-district="{escape(h["district"])}" '
        f'data-brand="{escape(h["brand"])}" data-price="{h["price"]}" '
        f'data-score="{h["score"]}" data-star="{h["star"]}" '
        f'data-reviews="{h["review_count"]}" data-breakfast="{h["breakfast"]}" '
        f'data-free-cancel="{h["free_cancel"]}" data-facilities="{escape(h["facilities"])}" '
        f'data-tags="{escape(h["tags"])}" data-badge="{escape(h.get("badge",""))}">'
        f'<div class="left-card" style="width:236px;min-height:236px"><div class="listcard" style="width:236px;height:236px;">'
        f'<a href="{escape(detail_url)}" class="card-wrap" aria-label="{escape(h["name"])}" style="display:flex;flex-direction:column;width:236px;height:236px;text-decoration:none;overflow:hidden;">'
        f'<div class="multi-images" style="width:236px;height:236px;transform:translateX(-236px);transition:all 200ms ease-in-out" aria-hidden="true">{imgs_html}</div>'
        f'</a>'
        f'<div class="operate-btn operate-btn-left" role="button" tabindex="0" aria-label="上一张"><i class="hotel_desktop_ctrip- ic ic_arrowleft"></i></div>'
        f'<div class="operate-btn operate-btn-right" role="button" tabindex="0" aria-label="下一张"><i class="hotel_desktop_ctrip- ic ic_arrowright"></i></div>'
        f'</div></div>'
        f'<div class="right-card" style="width:calc(100% - 268px)" data-offline-hotelid="{h["id"]}">'
        f'<div class="hotel-info">'
        f'<div class="hotel-head mgb-6"><div class="hotel-title">'
        f'<a href="{escape(detail_url)}" class="hotelName hotel-card-title-link" style="color:inherit;text-decoration:none;">{escape(h["name"])}</a>'
        f'<div class="hotelStar" aria-label="{h["star"]} out of 5 {escape(h["star_type"])}" role="img">{star_icons}</div>'
        f'{badge_html}</div></div>'
        f'<div class="hotel-comment mgb-6"><div class="comment-wrap"><div class="comment-info">'
        f'<div class="comment-score comment-score-c" aria-label="{h["score"]} out of 5"><span class="score" aria-hidden="true">{h["score"]}</span></div>'
        f'<span class="light-popover-trigger-wrapper"><span class="comment-desc">{escape(h["score_label"])}</span>'
        f'<span class="comment-num">{h["review_count"]}条点评</span></span></div>'
        f'<div class="comment-tags"><span class="split-dot"></span><span class="one-sentence-tag">"{escape(h["description"][:28])}…"</span></div></div></div>'
        f'<div class="hotel-position mgb-6"><i class="hotel_desktop_ctrip- ic ic_location position-icon" aria-hidden="true"></i>'
        f'<span class="position-desc">{escape(h["address"])}</span></div>'
        f'</div>'
        f'<div class="room-info">'
        f'<div class="room-left"><div class="room-left-info"><div class="room-name">{escape(room_name)}</div></div>'
        f'<div class="room-advantageTag" style="display:flex;gap:6px;flex-wrap:wrap;">{fc_tag}{bf_tag}</div></div>'
        f'<div class="room-right"><div class="room-price">'
        f'<div class="c-price-tag-v2"><div class="promotion-tag">会员专享</div><div class="promotion-tag">折扣券</div><p class="discount-tag">已优惠¥{discount}</p></div>'
        f'<div class="price-line"><span class="delete delete-tilt">¥{orig_price}</span><span class="sale">¥{h["price"]}</span><span class="price-suffix">起</span></div>'
        f'</div>'
        f'<div class="book-wrap"><a href="{escape(detail_url)}" class="book-btn" style="text-decoration:none;display:inline-flex;align-items:center;justify-content:center;"><span class="btn-txt">查看详情</span></a></div>'
        f'</div></div></div></div></div>'
    )


def install(app, connect):
    @app.get('/hotels')
    def hotel_entry():
        from account import get_session_state
        conn = connect()
        try:
            rows = [dict(r) for r in conn.execute(
                'SELECT * FROM hotels ORDER BY CASE city WHEN "上海" THEN 0 WHEN "北京" THEN 1 WHEN "杭州" THEN 2 WHEN "三亚" THEN 3 ELSE 4 END, score DESC, id ASC'
            ).fetchall()]
        finally:
            conn.close()
        active_city = (request.args.get('city') or request.args.get('destination') or '上海').strip()
        return render_template(
            'hotels_home.html',
            page_title='携程酒店预订 - 国内海外酒店价格查询【携程酒店】',
            session_state=get_session_state(connect),
            featured_hotels=rows[:24],
            active_city=active_city,
        )

    @app.get('/api/hotels/search')
    def api_hotels_search():
        hotels, meta = _query_hotels(connect, request.args)
        return jsonify({'hotels': hotels, 'meta': meta})

    @app.get('/hotels/results')
    def hotel_results():
        hotels, meta = _query_hotels(connect, request.args)
        stay = _parse_stay_params(request.args)
        stay_qs = urlencode({
            'checkin': stay['checkin'],
            'checkout': stay['checkout'],
            'rooms': stay['rooms'],
            'adults': stay['adults'],
            'children': stay['children'],
        })

        html = render_template('capture-hotel-results.html')
        dest = meta['destination']
        html = re.sub(
            r'<title>.*?</title>',
            f'<title>{escape(dest)}酒店预订, {escape(dest)}酒店价格查询【携程酒店】</title>',
            html,
            count=1,
            flags=re.S,
        )
        html = html.replace(
            '<div class="mQ3Gz5qB_CfJh77rZH0r">上海</div>',
            f'<div class="mQ3Gz5qB_CfJh77rZH0r">{escape(dest)}</div>',
            1,
        )
        html = html.replace(
            '找到9354家酒店',
            f'找到{meta["count"]}家酒店',
        )
        html = html.replace(
            '<span class="crumbSeo_crumb_content__4Lj_q">上海酒店</span>',
            f'<span class="crumbSeo_crumb_content__4Lj_q">{escape(dest)}酒店</span>',
            1,
        )

        marker_start = '<div class="hotel-list">'
        marker_end = '<div class="none-ref" style="height:0"></div>'
        s_idx = html.find(marker_start)
        e_idx = html.find(marker_end)
        if s_idx != -1 and e_idx != -1 and e_idx > s_idx:
            if hotels:
                cards_html = ''.join(_render_hotel_card_html(h, stay_qs) for h in hotels)
            else:
                cards_html = (
                    '<div class="list-item" id="hotel-results-empty" style="background:#fff;border-radius:8px;padding:48px 24px;text-align:center;">'
                    f'<h3 style="margin:0 0 10px;color:#0f294d;">暂未找到符合“{escape(dest)}{" " + escape(meta["keyword"]) if meta["keyword"] else ""}”条件的酒店</h3>'
                    '<p style="margin:0 0 16px;color:#66758c;">建议更换目的地城市（支持上海、北京、三亚、杭州、成都、广州）或清除筛选条件重试。</p>'
                    '<a href="/hotels/results?destination=%E4%B8%8A%E6%B5%B7" style="display:inline-block;padding:8px 20px;background:#0086f6;color:#fff;border-radius:4px;text-decoration:none;">查看全部热门酒店</a>'
                    '</div>'
                )
            html = html[: s_idx + len(marker_start)] + cards_html + html[e_idx:]
        return html

    @app.get('/hotels/<int:hotel_id>')
    def hotel_detail(hotel_id):
        stay = _parse_stay_params(request.args)
        conn = connect()
        try:
            hotel_row = conn.execute('SELECT * FROM hotels WHERE id = ?', (hotel_id,)).fetchone()
            if not hotel_row:
                abort(404)
            hotel = dict(hotel_row)
            hotel['gallery'] = json.loads(hotel['gallery_json']) if hotel.get('gallery_json') else [hotel['image']]
            hotel['tag_list'] = [t.strip() for t in hotel['tags'].split(',') if t.strip()]
            hotel['facility_list'] = [f.strip() for f in hotel['facilities'].split(',') if f.strip()]
            rooms = [dict(r) for r in conn.execute('SELECT * FROM hotel_rooms WHERE hotel_id = ? ORDER BY price ASC', (hotel_id,)).fetchall()]
            fav = conn.execute("SELECT 1 FROM favorites WHERE item_type = 'hotel' AND item_id = ?", (str(hotel_id),)).fetchone()
            is_favorited = bool(fav)
        finally:
            conn.close()

        if hotel['detail_captured'] and hotel_id in (15330994, 6245432, 131955233, 126754829):
            return render_template(f'capture-hotel-{hotel_id}.html')

        return render_template(
            'hotel_detail_dynamic.html',
            hotel=hotel,
            rooms=rooms,
            stay=stay,
            is_favorited=is_favorited,
        )

    @app.get('/api/hotels/<int:hotel_id>/info')
    def api_hotel_info(hotel_id):
        conn = connect()
        try:
            hotel_row = conn.execute('SELECT * FROM hotels WHERE id = ?', (hotel_id,)).fetchone()
            if not hotel_row:
                abort(404)
            hotel = dict(hotel_row)
            hotel['gallery'] = json.loads(hotel['gallery_json']) if hotel.get('gallery_json') else [hotel['image']]
            rooms = [dict(r) for r in conn.execute('SELECT * FROM hotel_rooms WHERE hotel_id = ? ORDER BY price ASC', (hotel_id,)).fetchall()]
            fav = conn.execute("SELECT 1 FROM favorites WHERE item_type = 'hotel' AND item_id = ?", (str(hotel_id),)).fetchone()
        finally:
            conn.close()
        return jsonify({'hotel': hotel, 'rooms': rooms, 'favorited': bool(fav)})

    @app.get('/hotels/<int:hotel_id>/book')
    def hotel_book(hotel_id):
        stay = _parse_stay_params(request.args)
        room_id_raw = request.args.get('room_id', '').strip()
        room_name_override = request.args.get('room', '').strip()
        price_override = request.args.get('price', '').strip()

        conn = connect()
        try:
            hotel_row = conn.execute('SELECT * FROM hotels WHERE id = ?', (hotel_id,)).fetchone()
            if not hotel_row:
                abort(404)
            hotel = dict(hotel_row)
            rooms = [dict(r) for r in conn.execute('SELECT * FROM hotel_rooms WHERE hotel_id = ? ORDER BY price ASC', (hotel_id,)).fetchall()]
            passengers = [dict(r) for r in conn.execute('SELECT * FROM frequent_passengers ORDER BY is_default DESC, id ASC').fetchall()]
            profile_row = conn.execute('SELECT * FROM user_profile WHERE id = 1').fetchone()
        finally:
            conn.close()

        selected_room = None
        if room_id_raw.isdigit():
            rid = int(room_id_raw)
            selected_room = next((r for r in rooms if r['id'] == rid), None)
        if not selected_room and room_name_override:
            selected_room = next((r for r in rooms if room_name_override in r['name'] or r['name'] in room_name_override), None)
        if not selected_room:
            selected_room = rooms[0] if rooms else {
                'id': hotel_id * 10 + 1,
                'hotel_id': hotel_id,
                'name': room_name_override or '舒适大床房',
                'bed_type': '1张1.8米大床',
                'area': '24㎡',
                'floor': '3-8层',
                'window_info': '有窗',
                'breakfast': '含双早' if hotel['breakfast'] else '不含早',
                'cancel_policy': '入住当天18:00前免费取消',
                'price': hotel['price'],
                'original_price': int(round(hotel['price'] * 1.15)),
                'promo_tag': '会员专享',
                'image': hotel['image'],
            }
        else:
            selected_room = dict(selected_room)
            if room_name_override and len(room_name_override) <= 40:
                selected_room['name'] = room_name_override
            if price_override.isdigit() and 30 <= int(price_override) <= 20000:
                selected_room['price'] = int(price_override)

        unit_price = int(selected_room['price'])
        subtotal = unit_price * stay['rooms'] * stay['nights']
        coupon = 30 if subtotal >= 300 else (15 if subtotal >= 150 else 0)
        final_total = max(1, subtotal - coupon)

        return render_template(
            'hotel_book.html',
            hotel=hotel,
            room=selected_room,
            all_rooms=rooms,
            stay=stay,
            passengers=passengers,
            profile=dict(profile_row) if profile_row else {},
            pricing={
                'unit_price': unit_price,
                'subtotal': subtotal,
                'coupon': coupon,
                'total': final_total,
            },
            error_msg=request.args.get('error', ''),
        )

    @app.post('/hotels/create-order')
    def hotel_create_order():
        hotel_id_raw = (request.form.get('hotel_id') or '').strip()
        if not hotel_id_raw.isdigit():
            abort(400)
        hotel_id = int(hotel_id_raw)
        room_id_raw = (request.form.get('room_id') or '').strip()
        room_name = (request.form.get('room_name') or '').strip()
        guest_name = (request.form.get('guest_name') or '').strip()
        extra_guests = [g.strip() for g in request.form.getlist('extra_guest') if g.strip()]
        email = (request.form.get('email') or '').strip()
        phone = (request.form.get('phone') or '').strip()
        arrival_time = (request.form.get('arrival_time') or '14:00 - 18:00').strip()
        special_request = (request.form.get('special_request') or '无特殊要求').strip()
        notes = (request.form.get('notes') or '').strip()
        stay = _parse_stay_params(request.form)

        if len(guest_name) < 2 or not re.fullmatch(r'1\d{10}', phone):
            qs = urlencode({
                'room_id': room_id_raw,
                'checkin': stay['checkin'],
                'checkout': stay['checkout'],
                'rooms': stay['rooms'],
                'adults': stay['adults'],
                'children': stay['children'],
                'error': '请填写有效的住客姓名（至少2个字符）和11位联系手机号',
            })
            return redirect(f'/hotels/{hotel_id}/book?{qs}')

        conn = connect()
        try:
            hotel_row = conn.execute('SELECT * FROM hotels WHERE id = ?', (hotel_id,)).fetchone()
            if not hotel_row:
                abort(404)
            hotel = dict(hotel_row)
            room_row = None
            if room_id_raw.isdigit():
                room_row = conn.execute(
                    'SELECT * FROM hotel_rooms WHERE id = ? AND hotel_id = ?',
                    (int(room_id_raw), hotel_id),
                ).fetchone()
            if not room_row:
                room_row = conn.execute(
                    'SELECT * FROM hotel_rooms WHERE hotel_id = ? ORDER BY price ASC LIMIT 1',
                    (hotel_id,),
                ).fetchone()

            unit_price = int(room_row['price']) if room_row else int(hotel['price'])
            posted_price = (request.form.get('unit_price') or '').strip()
            if posted_price.isdigit() and 30 <= int(posted_price) <= 20000 and hotel['detail_captured']:
                unit_price = int(posted_price)

            final_room_name = room_name or (room_row['name'] if room_row else '精选大床房')
            breakfast_str = room_row['breakfast'] if room_row else ('含双早' if hotel['breakfast'] else '不含早')
            subtotal = unit_price * stay['rooms'] * stay['nights']
            coupon = 30 if subtotal >= 300 else (15 if subtotal >= 150 else 0)
            final_total = max(1, subtotal - coupon)

            all_guests = [guest_name] + extra_guests
            passenger_label = '、'.join(all_guests)

            conn.execute('BEGIN IMMEDIATE')
            count = conn.execute('SELECT COUNT(*) FROM orders').fetchone()[0]
            seq = count + 1
            ident = f'CT26{seq:04d}'
            while conn.execute('SELECT 1 FROM orders WHERE id = ?', (ident,)).fetchone():
                seq += 1
                ident = f'CT26{seq:04d}'

            subtitle = f"{final_room_name} · {stay['rooms']}间{stay['nights']}晚 ({stay['checkin']} 至 {stay['checkout']})"
            timeline = (
                f"2026-11-04 09:00 创建酒店订单（{final_room_name}，{stay['rooms']}间{stay['nights']}晚）"
                f"|2026-11-04 09:01 在线支付成功 ¥{final_total:g}，酒店已确认留房"
            )
            meta = {
                'hotel_id': hotel_id,
                'room_id': room_row['id'] if room_row else 0,
                'room_name': final_room_name,
                'checkin': stay['checkin'],
                'checkout': stay['checkout'],
                'nights': stay['nights'],
                'rooms': stay['rooms'],
                'guests': len(all_guests),
                'breakfast': breakfast_str,
                'phone': phone,
                'email': email,
                'arrival_time': arrival_time,
                'special_request': special_request,
                'notes': notes,
                'unit_price': unit_price,
                'coupon': coupon,
            }
            conn.execute(
                'INSERT INTO orders (id, kind, origin, destination, travel_date, passenger, total, status, timeline, created_at, title, subtitle, meta_json, deleted) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,0)',
                (
                    ident, 'hotel', hotel['city'], hotel['name'], stay['checkin'],
                    passenger_label, float(final_total), '待出行', timeline,
                    '2026-11-04 09:00', hotel['name'], subtitle, json.dumps(meta, ensure_ascii=False),
                ),
            )
            conn.execute(
                'INSERT INTO booking_details (order_id, service, seat, phone, document, trip, return_date) VALUES (?,?,?,?,?,?,?)',
                (ident, final_room_name, f"{stay['rooms']}间{stay['nights']}晚", phone, '', 'hotel', stay['checkout']),
            )
            conn.execute(
                'INSERT INTO notifications (title, category, content, sent_at, is_read, order_id, deleted) VALUES (?,?,?,?,0,?,0)',
                (
                    f"酒店预订成功：{hotel['name']}（{stay['checkin']}入住）",
                    '订单提醒',
                    f"尊敬的黄金贵宾，您的酒店订单 {ident} 已确认！{hotel['name']} {subtitle}，住客 {passenger_label}，实付 ¥{final_total:g}。入住当天18:00前可免费取消。",
                    '2026-11-04 09:01',
                    ident,
                ),
            )
            conn.commit()
        finally:
            conn.close()

        return redirect('/orders/' + ident)

    @app.get('/api/hotels/fragments/<name>')
    def hotel_fragment(name):
        review_state = re.fullmatch(r'126754829-reviews-s[0-3]-t(?:[0-9]|1[0-5])', name)
        if not review_state and name not in (
            'destination-cities', 'destination-shanghai', 'destination-empty', 'destination-error',
            'keyword-loading', 'guest-ages', 'room-dialog', 'calendar',
            '126754829-room', '126754829-policy', '126754829-facilities', '126754829-location',
            '126754829-reviews', '126754829-room-518117764', '126754829-room-518115874',
            '126754829-room-518115897', '126754829-room-518117804',
        ):
            abort(404)
        return app.response_class(render_template(f'hotel-{name}.html'), mimetype='text/html')

    @app.get('/api/hotels/fixtures')
    def hotel_fixtures():
        return jsonify(json.loads((Path(app.root_path) / 'hotel-fixtures.json').read_text()))
