import datetime
import json
import re
from urllib.parse import urlencode

from flask import abort, jsonify, redirect, render_template, request, session
from markupsafe import escape
from rail_catalog import entries as rail_entries

TODAY = datetime.date(2026, 11, 4)
CITIES = (
    '上海', '北京', '杭州', '南京', '广州', '天津', '武汉', '西安', '郑州',
    '成都', '深圳', '苏州', '济南', '无锡', '常州', '合肥', '大连', '长春',
    '贵阳', '重庆', '青岛', '长沙', '厦门', '昆明', '三亚', '福州',
    '空城', '无结果', '故障', '错误',
)
TRAINS = rail_entries()

AIRPORT_NAMES = {
    '上海': '上海虹桥T2',
    '北京': '北京首都T3',
    '广州': '广州白云T2',
    '深圳': '深圳宝安T3',
    '成都': '成都双流T2',
    '三亚': '三亚凤凰T1',
    '杭州': '杭州萧山T4',
    '南京': '南京禄口T2',
    '郑州': '郑州新郑T2',
    '大连': '大连周水子',
    '长春': '长春龙嘉T2',
    '贵阳': '贵阳龙洞堡T3',
    '西安': '西安咸阳T3',
    '厦门': '厦门高崎T3',
    '昆明': '昆明长水',
    '重庆': '重庆江北T3',
    '青岛': '青岛胶东',
    '武汉': '武汉天河T3',
    '长沙': '长沙黄花T2',
    '天津': '天津滨海T2',
    '济南': '济南遥墙',
    '合肥': '合肥新桥',
    '福州': '福州长乐',
}


def page(content, page_title='携程旅行网', active_nav=''):
    return render_template('layout.html', content=content, page_title=page_title, active_nav=active_nav)


def hidden(values):
    return ''.join(
        f'<input type="hidden" name="{escape(key)}" value="{escape(value)}">'
        for key, value in values.items()
    )


def notice(message, back='/trains', status=200, active_nav=''):
    return (
        page(
            f'<section class="panel modal"><h1>请检查查询条件</h1>'
            f'<p role="alert" id="validation-error">{escape(message)}</p>'
            f'<a class="btn" id="modify-search" href="{escape(back)}">返回修改</a></section>',
            page_title='查询提示 - 携程旅行网',
            active_nav=active_nav,
        ),
        status,
    )


def date_error(values):
    try:
        departure = datetime.date.fromisoformat(values.get('date', ''))
        if departure < TODAY:
            return '出发日期不能早于今天（2026-11-04）'
        if values.get('trip') == 'round':
            returning = datetime.date.fromisoformat(values.get('return_date', ''))
            if returning < departure:
                return '返回日期不能早于出发日期'
    except ValueError:
        return '请选择有效日期，格式为 YYYY-MM-DD'
    return None


def search_error(values):
    origin = values.get('origin', '')
    destination = values.get('destination', '')
    if not origin or not destination:
        return '请输入出发城市和到达城市'
    if origin == destination:
        return '出发城市和到达城市不能相同'
    if origin not in CITIES or destination not in CITIES:
        return '请输入有效城市，请从城市建议中选择'
    if values.get('trip', 'oneway') not in ('oneway', 'round', 'transfer') or values.get('passenger_type', 'adult') not in ('adult', 'child'):
        return '请选择有效行程与乘客类型'
    return date_error(values)


def get_flights_for_route(connect, origin: str = '', destination: str = '') -> list[dict]:
    conn = connect()
    try:
        if origin and destination:
            rows = conn.execute(
                'SELECT * FROM flights WHERE origin = ? AND destination = ? ORDER BY departure ASC',
                (origin, destination),
            ).fetchall()
            if rows:
                return [dict(r, available=bool(r['available']), direct=bool(r['direct'])) for r in rows]
            # Deterministic fallback synthesized from existing SQLite carrier templates
            templates = conn.execute('SELECT * FROM flights ORDER BY id ASC LIMIT 4').fetchall()
            out = []
            oa = AIRPORT_NAMES.get(origin, f'{origin}国际机场')
            da = AIRPORT_NAMES.get(destination, f'{destination}国际机场')
            seed_hash = sum(ord(c) for c in (origin + destination)) % 180
            for idx, tmpl in enumerate(templates):
                t = dict(tmpl)
                code_num = 5100 + ((seed_hash + idx * 137) % 880)
                prefix = re.match(r'[A-Z0-9]{2}', t['service']).group(0)
                out.append({
                    'id': 9000 + idx,
                    'service': f'{prefix}{code_num}',
                    'carrier': t['carrier'],
                    'origin': origin,
                    'destination': destination,
                    'origin_airport': oa,
                    'destination_airport': da,
                    'departure': t['departure'],
                    'arrival': t['arrival'],
                    'duration': t['duration'],
                    'price': max(380, int(t['price']) - 40 + (seed_hash % 120)),
                    'business_price': max(1280, int(t['business_price']) - 80 + (seed_hash % 200)),
                    'available': True,
                    'direct': True,
                    'ontime_rate': t['ontime_rate'],
                    'aircraft': t['aircraft'],
                    'discount_tag': t['discount_tag'],
                })
            return out
        rows = conn.execute('SELECT * FROM flights ORDER BY id ASC').fetchall()
        return [dict(r, available=bool(r['available']), direct=bool(r['direct'])) for r in rows]
    finally:
        conn.close()


def selection(connect, values):
    kind = values.get('kind', '')
    origin = values.get('o', values.get('origin', ''))
    destination = values.get('d', values.get('destination', ''))
    if kind == 'trains':
        catalogue = TRAINS
    elif kind == 'flights':
        catalogue = get_flights_for_route(connect, origin, destination)
        if not any(item['service'] == values.get('service') for item in catalogue):
            catalogue = get_flights_for_route(connect)
    else:
        return None
    service = next((item for item in catalogue if item['service'] == values.get('service')), None)
    if not service or not service['available']:
        return None
    if kind == 'trains':
        seats = {'二等座': 0, '一等座': 220, '商务座': 600}
    else:
        biz_diff = max(600, int(service.get('business_price', service['price'] + 800)) - int(service['price']))
        seats = {'经济舱': 0, '公务舱': biz_diff}
    seat = values.get('seat', '公务舱' if kind == 'flights' and values.get('cabin') == 'business' else next(iter(seats)))
    if seat not in seats:
        return None
    total = service['price'] + seats[seat]
    if values.get('passenger_type') == 'child':
        total = round(total * 0.5, 2)
    if values.get('trip') == 'round':
        total *= 2
    return {**service, 'seat': seat, 'total': total}


def validated_trip(values):
    mapped = {
        'origin': values.get('o', values.get('origin', '')),
        'destination': values.get('d', values.get('destination', '')),
        'date': values.get('date', ''),
        'trip': values.get('trip', 'oneway'),
        'return_date': values.get('return_date', ''),
        'passenger_type': values.get('passenger_type', 'adult'),
    }
    return search_error(mapped)


def _load_frequent_passengers(connect) -> list[dict]:
    conn = connect()
    try:
        return [
            dict(r)
            for r in conn.execute(
                'SELECT id, name, id_type, id_number, phone, is_default FROM frequent_passengers ORDER BY is_default DESC, id ASC'
            ).fetchall()
        ]
    finally:
        conn.close()


def install(app, connect):
    @app.get('/api/services/<kind>')
    def services(kind):
        if kind not in ('trains', 'flights'):
            abort(404)
        if kind == 'trains':
            return jsonify(TRAINS)
        origin = request.args.get('origin', '').strip()
        destination = request.args.get('destination', '').strip()
        return jsonify(get_flights_for_route(connect, origin, destination))

    @app.get('/api/flights/deals')
    def flight_deals():
        carrier = request.args.get('carrier', '').strip()
        origin = request.args.get('origin', '').strip()
        conn = connect()
        try:
            sql = 'SELECT * FROM flights WHERE available = 1'
            params = []
            if carrier and carrier != '全部':
                sql += ' AND carrier = ?'
                params.append(carrier)
            if origin:
                sql += ' AND origin = ?'
                params.append(origin)
            sql += ' ORDER BY price ASC LIMIT 12'
            rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        finally:
            conn.close()
        return jsonify({'deals': rows})

    @app.get('/flights')
    def flights():
        return render_template('capture-flight-home.html')

    @app.get('/<kind>/results')
    def results(kind):
        if kind not in ('trains', 'flights'):
            abort(404)
        error = search_error(request.args)
        if error:
            return notice(error, '/' + kind + '?' + urlencode(request.args), active_nav=kind)
        origin = request.args['origin']
        destination = request.args['destination']
        travel_date = request.args['date']
        if destination in ('空城', '无结果', '故障', '错误'):
            empty = destination in ('空城', '无结果')
            title = '暂未找到合适行程' if empty else '查询暂时失败'
            return page(
                f'<section class="panel modal"><h1 id="result-state">{title}</h1>'
                f'<p>当前查询暂无可售班次，请更换出发/到达城市或日期重新查询。</p>'
                f'<a id="retry-search" class="btn" href="/{kind}?{escape(urlencode(request.args))}">返回修改</a></section>',
                page_title=f'{title} - 携程旅行网',
                active_nav=kind,
            )
        if kind == 'trains':
            return render_template('capture-train-results.html')

        route_flights = get_flights_for_route(connect, origin, destination)
        cabin = request.args.get('cabin', 'all')
        carriers = sorted({f['carrier'] for f in route_flights})
        carrier_opts = '<option value="">全部航司</option>' + ''.join(
            f'<option value="{escape(c)}" {"selected" if request.args.get("carrier") == c else ""}>{escape(c)}</option>'
            for c in carriers
        )
        items = ''
        for f in route_flights:
            display_price = int(f['business_price']) if cabin == 'business' else int(f['price'])
            params = dict(request.args)
            params.update(kind=kind, o=params.pop('origin'), d=params.pop('destination'), service=f['service'])
            dur_h, dur_m = divmod(int(f['duration']), 60)
            dur_str = f'{dur_h}小时{dur_m}分' if dur_m else f'{dur_h}小时'
            action = (
                f'<a class="btn choose-service" id="choose-{escape(f["service"])}" href="/select?{escape(urlencode(params))}">订票</a>'
                if f['available']
                else '<span>售罄</span>'
            )
            items += (
                f'<article class="result flight-result" '
                f'data-service="{escape(f["service"])}" data-price="{display_price}" '
                f'data-time="{escape(f["departure"])}" data-duration="{f["duration"]}" '
                f'data-available="{str(f["available"]).lower()}" data-carrier="{escape(f["carrier"])}" '
                f'data-direct="{str(f["direct"]).lower()}">'
                f'<div><b>{escape(f["carrier"])}</b><p>{escape(f["service"])} · {escape(f["aircraft"])}</p>'
                f'<small style="color:#068953;">准点率 {escape(f["ontime_rate"])} · {escape(f["discount_tag"])}</small></div>'
                f'<div><strong>{escape(f["departure"])}</strong><p>{escape(f["origin_airport"])}</p></div>'
                f'<div style="text-align:center;"><small>{dur_str}</small><p style="margin:2px 0;color:#0086f6;">{"直飞" if f["direct"] else "经停"}</p></div>'
                f'<div><strong>{escape(f["arrival"])}</strong><p>{escape(f["destination_airport"])}</p></div>'
                f'<div style="text-align:right;"><b class="price">¥{display_price}起</b><div style="font-size:12px;color:#8592a6;">{"公务舱" if cabin == "business" else "经济舱"}</div></div>'
                f'{action}</article>'
            )

        return page(
            f'<section class="results" id="flight-results">'
            f'<h1>{escape(origin)} → {escape(destination)} <small>{escape(travel_date)} · 共 {len(route_flights)} 个直飞航班</small></h1>'
            f'<div class="filters">'
            f'<button type="button" id="flight-sort-price">低价优先</button>'
            f'<button type="button" id="flight-sort-time">起飞时间</button>'
            f'<label><input type="checkbox" id="flight-available">仅显示有票航班</label>'
            f'<label><input type="checkbox" id="flight-direct" checked>仅看直飞</label>'
            f'<label>航空公司 <select id="flight-carrier">{carrier_opts}</select></label>'
            f'<button type="button" id="flight-filter-reset">全部重置</button>'
            f'<a href="/flights?{escape(urlencode(request.args))}">修改搜索</a>'
            f'</div>'
            f'<div id="flight-items">{items}</div>'
            f'<p id="flight-empty" hidden>暂无符合筛选条件的航班</p>'
            f'</section>',
            page_title=f'{origin}到{destination}机票查询预订 - 携程机票',
            active_nav='flights',
        )

    @app.get('/select')
    def select_service():
        values = request.args
        kind = values.get('kind', '')
        error = validated_trip(values)
        item = selection(connect, values)
        if error or not item:
            return notice(error or '无效或不可售的班次', '/' + (kind if kind in ('trains', 'flights') else 'trains'), active_nav=kind)
        seats = ('二等座', '一等座', '商务座') if kind == 'trains' else ('经济舱', '公务舱')
        if kind == 'flights' and values.get('cabin') in ('economy', 'business'):
            seats = ('经济舱',) if values['cabin'] == 'economy' else ('公务舱',)
        options = ''
        for idx, seat in enumerate(seats):
            params = dict(values, seat=seat)
            chosen = selection(connect, params)
            options += (
                f'<a class="seat-option" id="seat-{idx}" href="/passenger?{escape(urlencode(params))}">'
                f'<strong>{seat}</strong>'
                f'<span class="price">¥{chosen["total"]:g}</span>'
                f'<span>预订 ›</span></a>'
            )
        back_params = dict(values, origin=values['o'], destination=values['d'])
        channel_label = '携程机票' if kind == 'flights' else '携程火车票'
        return page(
            f'<section class="panel modal"><h1>选择{"舱位" if kind == "flights" else "席别"}</h1>'
            f'<h2>{escape(values["o"])} → {escape(values["d"])}　{escape(item["service"])}</h2>'
            f'<p>{escape(values["date"])}　{escape(item["departure"])} — {escape(item["arrival"])}</p>'
            f'{options}'
            f'<a href="/{escape(kind)}/results?{escape(urlencode(back_params))}">返回查询结果</a></section>',
            page_title=f'选择{"舱位" if kind == "flights" else "席别"} {values["o"]}→{values["d"]} - {channel_label}',
            active_nav=kind,
        )

    @app.get('/passenger')
    def passenger():
        values = request.args
        kind = values.get('kind', '')
        item = selection(connect, values)
        error = validated_trip(values)
        if error or not item:
            return notice(error or '请选择有效的班次与席别', '/' + (kind if kind in ('trains', 'flights') else 'trains'), active_nav=kind)
        fields = {key: value for key, value in values.items() if key not in ('passenger', 'phone', 'document', 'price', 'consent')}
        drafts = session.get('drafts', {})
        draft = drafts.get(kind, {}) if isinstance(drafts, dict) else {}
        if values.get('passenger') or values.get('document') or values.get('phone'):
            draft = {
                'passenger': values.get('passenger', draft.get('passenger', '')),
                'document': values.get('document', draft.get('document', '')),
                'phone': values.get('phone', draft.get('phone', '')),
            }
        freq_passengers = _load_frequent_passengers(connect)
        if kind == 'trains':
            return render_template(
                'capture-train-passenger.html',
                values=values,
                item=item,
                fields=fields,
                draft=draft,
                frequent_passengers=freq_passengers,
            )

        pax_chips = ''
        if freq_passengers:
            chips = ''.join(
                f'<button type="button" class="quick-pax-chip" data-name="{escape(p["name"])}" '
                f'data-doc="{escape(p["id_number"])}" data-phone="{escape(p["phone"])}">{escape(p["name"])}</button>'
                for p in freq_passengers
            )
            pax_chips = f'<div class="quick-pax-bar" style="margin:14px 0;padding:10px 14px;background:#f4f9ff;border:1px solid #d5e8ff;border-radius:8px;display:flex;gap:8px;align-items:center;flex-wrap:wrap;"><span style="font-size:13px;color:#455873;font-weight:600;">常用乘机人：</span>{chips}</div>'

        return page(
            f'''<section class="panel modal"><ol class="progress"><li>选择航班</li><li aria-current="step">填写乘机人</li><li>确认订单</li></ol>
            <h1>填写乘机人信息</h1>
            <p>{escape(values['o'])} → {escape(values['d'])}　{escape(item['service'])} · {escape(item['seat'])} · ¥{item['total']:g}</p>
            {pax_chips}
            <form id="passenger-form" action="/review" method="post" novalidate>{hidden(fields)}
            <label>乘机人姓名<input id="passenger-name" name="passenger" required minlength="2" maxlength="30" value="{escape(draft.get('passenger',''))}" placeholder="请填写与证件一致的姓名"></label>
            <label>身份证号 / 证件号码<input id="passenger-document" name="document" pattern="([0-9]{{17}}[0-9Xx]|SIM[0-9]{{6}})" required value="{escape(draft.get('document',''))}" placeholder="请输入18位身份证号"></label>
            <label>联系手机<input id="contact-phone" name="phone" pattern="1[0-9]{{10}}" required value="{escape(draft.get('phone',''))}" placeholder="请输入11位手机号"></label>
            <label><input id="passenger-consent" name="consent" type="checkbox" value="yes" required> 我已阅读并同意机票预订与退改签规则</label>
            <p id="passenger-validation" role="alert" style="color:#cf1322;font-weight:500;"></p>
            <button class="btn" id="review-price" type="submit">价格明细</button></form></section>''',
            page_title=f'填写乘机人信息 {values["o"]}→{values["d"]} - 携程机票',
            active_nav='flights',
        )

    @app.route('/review', methods=['GET', 'POST'])
    def review():
        if request.method == 'POST':
            values = dict(request.form)
            kind = values.get('kind', '')
        else:
            kind = request.args.get('kind', session.get('last_draft_kind', ''))
            drafts = session.get('drafts', {})
            values = drafts.get(kind, {}) if isinstance(drafts, dict) else {}
        item = selection(connect, values)
        error = validated_trip(values)
        if error or not item:
            return notice(error or '请先选择班次并填写乘客信息', '/' + (kind if kind in ('trains', 'flights') else 'trains'), active_nav=kind)

        passenger_name = (values.get('passenger') or '').strip()
        document = (values.get('document') or '').strip().upper()
        phone = (values.get('phone') or '').strip()
        valid_name = bool(re.fullmatch(r'[\u4e00-\u9fffA-Za-z ·]{2,30}', passenger_name))
        valid_doc = bool(re.fullmatch(r'(?:\d{17}[\dXx]|SIM\d{6})', document))
        valid_phone = bool(re.fullmatch(r'1\d{10}', phone))
        if not valid_name or not valid_doc or not valid_phone or values.get('consent') != 'yes':
            back_qs = urlencode({k: v for k, v in values.items() if k != 'consent'})
            return notice('请填写有效的乘客姓名、18位身份证号和11位手机号码，并勾选同意预订规则', '/passenger?' + back_qs, active_nav=kind)

        values['passenger'] = passenger_name
        values['document'] = document
        values['phone'] = phone
        drafts = dict(session.get('drafts', {}))
        drafts[kind] = values
        session['drafts'] = drafts
        session['last_draft_kind'] = kind
        session['reviewed_kind'] = kind
        session['reviewed'] = True

        back_params = {k: v for k, v in values.items() if k != 'consent'}
        back_href = '/passenger?' + urlencode(back_params)
        channel_label = '携程机票' if kind == 'flights' else '携程火车票'
        return page(
            f'''<section class="panel modal"><h1>订单确认</h1>
            <h2>{escape(values['o'])} → {escape(values['d'])}</h2>
            <p>{escape(values['date'])}　{escape(item['service'])} · {escape(item['seat'])}</p>
            <p>乘客：{escape(passenger_name)}　证件号：{escape(document)}　联系手机：{escape(phone)}</p>
            <div class="pricebox">
              <div class="row"><span>票价（{'往返两程' if values.get('trip') == 'round' else '单程'}）</span><span>¥{item['total']:g}</span></div>
              <div class="row"><span>机建燃油 / 服务费</span><span>¥0</span></div>
              <div class="row"><b>合计</b><b id="review-total" class="price">¥{item['total']:g}</b></div>
            </div>
            <p><a id="edit-passenger" href="{escape(back_href)}">返回修改乘客</a></p>
            <form method="post" action="/create-order"><input type="hidden" name="kind" value="{escape(kind)}"><button id="confirm-order" class="btn" type="submit">确认订单</button></form></section>''',
            page_title=f'订单确认 {values["o"]}→{values["d"]} - {channel_label}',
            active_nav=kind,
        )

    @app.post('/create-order')
    def create_order():
        kind = request.form.get('kind') or session.get('reviewed_kind') or session.get('last_draft_kind', '')
        drafts = session.get('drafts', {})
        values = drafts.get(kind, {}) if isinstance(drafts, dict) else {}
        item = selection(connect, values)
        if not session.get('reviewed') or not item:
            if session.get('last_order'):
                return redirect('/orders/' + session['last_order'])
            return notice('请先完成乘客资料和价格确认', '/trains', 400)

        connection = connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            count = connection.execute('SELECT COUNT(*) FROM orders').fetchone()[0]
            seq = count + 1
            ident = f'CT26{seq:04d}'
            while connection.execute('SELECT 1 FROM orders WHERE id = ?', (ident,)).fetchone():
                seq += 1
                ident = f'CT26{seq:04d}'

            order_kind = 'train' if kind == 'trains' else 'flight'
            title = f"{values['o']} → {values['d']} {item['service']}"
            subtitle = (
                f"{item.get('carrier', '') + ' · ' if item.get('carrier') else ''}"
                f"{item['departure']} - {item['arrival']} · {item['seat']}"
            )
            timeline = f"2026-11-04 09:00 创建订单|2026-11-04 09:01 支付成功并出票|班次 {item['service']} · {item['seat']}"
            meta = {
                'service': item['service'],
                'carrier': item.get('carrier', ''),
                'seat': item['seat'],
                'phone': values['phone'],
                'document': values['document'],
                'trip': values.get('trip', 'oneway'),
                'return_date': values.get('return_date', ''),
                'departure': item['departure'],
                'arrival': item['arrival'],
            }
            connection.execute(
                'INSERT INTO orders (id, kind, origin, destination, travel_date, passenger, total, status, timeline, created_at, title, subtitle, meta_json, deleted) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,0)',
                (
                    ident, order_kind, values['o'], values['d'], values['date'],
                    values['passenger'], item['total'], '待出行', timeline,
                    '2026-11-04 09:00', title, subtitle, json.dumps(meta, ensure_ascii=False),
                ),
            )
            connection.execute(
                'INSERT INTO booking_details (order_id, service, seat, phone, document, trip, return_date) VALUES (?,?,?,?,?,?,?)',
                (
                    ident, item['service'], item['seat'], values['phone'],
                    values['document'], values.get('trip', 'oneway'), values.get('return_date', ''),
                ),
            )
            connection.execute(
                'INSERT INTO notifications (title, category, content, sent_at, is_read, order_id, deleted) VALUES (?,?,?,?,0,?,0)',
                (
                    f"{'火车票' if order_kind == 'train' else '机票'}出票成功：{title}（{values['date']}）",
                    '订单提醒',
                    f"您预订的 {values['date']} {title}（{subtitle}，乘客 {values['passenger']}，实付 ¥{item['total']:g}）已成功出票，祝您旅途愉快。",
                    '2026-11-04 09:01',
                    ident,
                ),
            )
            connection.commit()
        finally:
            connection.close()

        session['reviewed'] = False
        session['last_order'] = ident
        return redirect('/orders/' + ident)

    @app.get('/api/state')
    def state():
        connection = connect()
        try:
            rows = [dict(row) for row in connection.execute('SELECT * FROM orders WHERE deleted = 0 ORDER BY id').fetchall()]
            unread = connection.execute('SELECT COUNT(*) FROM notifications WHERE deleted = 0 AND is_read = 0').fetchone()[0]
        finally:
            connection.close()
        return jsonify({
            'signed_in': not bool(session.get('signed_out', False)),
            'clock': '2026-11-04T09:00:00+08:00',
            'unread_notifications': int(unread),
            'orders': rows,
        })
