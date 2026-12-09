from __future__ import annotations

import datetime
import json
import sqlite3
from pathlib import Path
from urllib.parse import quote

from flask import abort, jsonify, render_template, request, session
from markupsafe import escape

from tools.seed_wave2_content import AI_ITINERARY_SEED_ROWS, TRAVEL_GUIDE_ROWS

BASE = Path(__file__).resolve().parent

DESTINATIONS: list[dict] = [
    {'name': '上海', 'region': '中国 · 华东', 'tag': '魔都地标 · 迪士尼 · 外滩夜景', 'rec_days': '3-4天', 'slug': 'shanghai', 'aliases': 'shanghai 魔都 外滩 迪士尼 东方明珠 陆家嘴 武康路'},
    {'name': '北京', 'region': '中国 · 华北', 'tag': '千年古都 · 故宫长城 · 环球度假区', 'rec_days': '4-5天', 'slug': 'beijing', 'aliases': 'beijing 帝都 故宫 长城 天坛 颐和园 环球影城 王府井'},
    {'name': '三亚', 'region': '中国 · 海南', 'tag': '热带海岛 · 蜈支洲岛 · 免税度假', 'rec_days': '4-5天', 'slug': 'sanya', 'aliases': 'sanya 海南 亚龙湾 海棠湾 蜈支洲岛 椰梦长廊 潜水'},
    {'name': '杭州', 'region': '中国 · 浙江', 'tag': '西湖十景 · 灵隐禅意 · 龙井茶香', 'rec_days': '2-3天', 'slug': 'hangzhou', 'aliases': 'hangzhou 西湖 灵隐寺 西溪湿地 雷峰塔 龙井 江南'},
    {'name': '成都', 'region': '中国 · 四川', 'tag': '大熊猫基地 · 宽窄巷子 · 川味火锅', 'rec_days': '3-4天', 'slug': 'chengdu', 'aliases': 'chengdu 四川 熊猫 太古里 春熙路 都江堰 青城山 火锅'},
    {'name': '广州', 'region': '中国 · 广东', 'tag': '广式早茶 · 小蛮腰珠江 · 长隆乐园', 'rec_days': '3天', 'slug': 'guangzhou', 'aliases': 'guangzhou 羊城 广州塔 小蛮腰 沙面 陈家祠 长隆 早茶'},
    {'name': '西安', 'region': '中国 · 陕西', 'tag': '十三朝古都 · 兵马俑 · 大唐不夜城', 'rec_days': '3-4天', 'slug': 'xian', 'aliases': 'xian 长安 陕西 兵马俑 大雁塔 城墙 回民街 华清宫'},
    {'name': '厦门', 'region': '中国 · 福建', 'tag': '鼓浪屿琴岛 · 环岛路骑行 · 沙坡尾', 'rec_days': '3天', 'slug': 'xiamen', 'aliases': 'xiamen 鹭岛 鼓浪屿 环岛路 沙坡尾 曾厝垵 植物园'},
    {'name': '云南丽江', 'region': '中国 · 云南', 'tag': '玉龙雪山 · 丽江古城 · 泸沽湖', 'rec_days': '5-6天', 'slug': '', 'aliases': 'yunnan lijiang 云南 丽江 大理 香格里拉 玉龙雪山 洱海 昆明'},
    {'name': '云南大理', 'region': '中国 · 云南', 'tag': '苍山洱海 · 环海骑行 · 喜洲古镇', 'rec_days': '4天', 'slug': '', 'aliases': 'yunnan dali 云南 大理 洱海 双廊 喜洲 古城'},
    {'name': '重庆', 'region': '中国 · 西南', 'tag': '8D魔幻山城 · 洪崖洞夜景 · 轻轨穿楼', 'rec_days': '3-4天', 'slug': '', 'aliases': 'chongqing 山城 洪崖洞 解放碑 李子坝 武隆 火锅'},
    {'name': '南京', 'region': '中国 · 江苏', 'tag': '六朝古都 · 夫子庙秦淮 · 钟山风景区', 'rec_days': '3天', 'slug': '', 'aliases': 'nanjing 金陵 夫子庙 秦淮河 中山陵 鸡鸣寺 博物院'},
    {'name': '苏州', 'region': '中国 · 江苏', 'tag': '古典园林 · 平江路评弹 · 周庄水乡', 'rec_days': '2-3天', 'slug': '', 'aliases': 'suzhou 姑苏 拙政园 平江路 寒山寺 金鸡湖 园林'},
    {'name': '青岛', 'region': '中国 · 山东', 'tag': '红瓦绿树 · 崂山看海 · 啤酒海鲜', 'rec_days': '3天', 'slug': '', 'aliases': 'qingdao 栈桥 八大关 崂山 信号山 啤酒'},
    {'name': '长沙', 'region': '中国 · 湖南', 'tag': '橘子洲头 · 岳麓山 · 湘菜夜市', 'rec_days': '3天', 'slug': '', 'aliases': 'changsha 橘子洲 岳麓山 五一广场 茶颜悦色 湘菜'},
    {'name': '桂林', 'region': '中国 · 广西', 'tag': '漓江山水 · 阳朔遇龙河 · 象鼻山', 'rec_days': '3-4天', 'slug': '', 'aliases': 'guilin yangshuo 漓江 阳朔 遇龙河 象鼻山 山水'},
    {'name': '香港', 'region': '中国香港', 'tag': '维多利亚港 · 太平山顶 · 港式茶餐厅', 'rec_days': '3-4天', 'slug': '', 'aliases': 'hongkong hk 维港 尖沙咀 中环 太平山 迪士尼'},
    {'name': '澳门', 'region': '中国澳门', 'tag': '大三巴牌坊 · 路氹度假区 · 葡式美食', 'rec_days': '2-3天', 'slug': '', 'aliases': 'macau 澳门 大三巴 官也街 威尼斯人 蛋挞'},
    {'name': '日本东京', 'region': '亚洲 · 日本', 'tag': '浅草寺 · 涩谷新宿 · 富士山一日游', 'rec_days': '5-6天', 'slug': '', 'aliases': 'japan tokyo 日本 东京 浅草 银座 涉谷 富士山 迪士尼'},
    {'name': '日本大阪与京都', 'region': '亚洲 · 日本', 'tag': '环球影城 · 清水寺古街 · 岚山枫叶', 'rec_days': '5-6天', 'slug': '', 'aliases': 'japan osaka kyoto 日本 大阪 京都 奈良 清水寺 道顿堀 心斋桥'},
    {'name': '泰国曼谷与普吉', 'region': '亚洲 · 泰国', 'tag': '大皇宫夜市 · 斯米兰出海 · 泰式SPA', 'rec_days': '5-6天', 'slug': '', 'aliases': 'thailand bangkok phuket 泰国 曼谷 清迈 普吉岛 海岛'},
    {'name': '新加坡', 'region': '亚洲 · 新加坡', 'tag': '滨海湾花园 · 圣淘沙 · 环球影城', 'rec_days': '4-5天', 'slug': '', 'aliases': 'singapore 狮城 滨海湾 圣淘沙 鱼尾狮 樟宜'},
]

GUIDE_BY_CITY = {g['city']: g for g in TRAVEL_GUIDE_ROWS}
DEST_BY_NAME = {d['name']: d for d in DESTINATIONS}

# In-memory fallback store when SQLite DB is not writable/present
_MEMORY_ITINERARIES: list[dict] = []


def _get_connection(connect):
    if connect is not None:
        return connect()
    db_path = BASE / 'instance.db'
    if db_path.exists():
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        return conn
    return None


def _ensure_ai_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        '''
        CREATE TABLE IF NOT EXISTS ai_itineraries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            origin TEXT NOT NULL DEFAULT '不限',
            destination TEXT NOT NULL,
            days INTEGER NOT NULL DEFAULT 3,
            date_label TEXT NOT NULL DEFAULT '3 天',
            preferences TEXT NOT NULL DEFAULT '',
            budget_estimate INTEGER NOT NULL DEFAULT 2500,
            plan_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        '''
    )


def _format_row(row: dict) -> dict:
    plan = row.get('plan')
    if plan is None:
        try:
            plan = json.loads(row.get('plan_json') or '{}')
        except json.JSONDecodeError:
            plan = {}
    dest = row['destination']
    origin = row.get('origin') or '不限'
    safe_origin = '上海' if origin in ('不限', '', dest) else origin
    if safe_origin == dest:
        safe_origin = '北京'
    dest_clean = dest.replace('云南', '').replace('日本', '').replace('泰国', '').split('与')[0]
    guide_slug = GUIDE_BY_CITY[dest]['slug'] if dest in GUIDE_BY_CITY else (
        GUIDE_BY_CITY[dest_clean]['slug'] if dest_clean in GUIDE_BY_CITY else ''
    )
    links = {
        'hotels_url': f'/hotels/results?destination={quote(dest_clean)}',
        'flights_url': f'/flights/results?origin={quote(safe_origin)}&destination={quote(dest_clean)}&date=2026-11-04&trip=oneway',
        'trains_url': f'/trains/results?origin={quote(safe_origin)}&destination={quote(dest_clean)}&date=2026-11-04&trip=oneway',
        'vacations_url': f'/vacations/results?destination={quote(dest_clean)}',
        'guide_url': f'/guides/{guide_slug}' if guide_slug else '/guides/community',
    }
    return {
        'id': row['id'],
        'title': row['title'],
        'origin': origin,
        'destination': dest,
        'days': int(row['days']),
        'date_label': row.get('date_label') or f"{row['days']} 天",
        'preferences': row.get('preferences') or '',
        'budget_estimate': int(row.get('budget_estimate') or plan.get('budget', {}).get('total', 2500)),
        'created_at': row.get('created_at') or '2026-11-04 09:00',
        'plan': plan,
        'links': links,
    }


def _list_itineraries(connect) -> list[dict]:
    conn = _get_connection(connect)
    if conn is not None:
        try:
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ai_itineraries'"
            ).fetchone()
            if exists:
                rows = [dict(r) for r in conn.execute('SELECT * FROM ai_itineraries ORDER BY id DESC').fetchall()]
                return [_format_row(r) for r in rows]
        except sqlite3.Error:
            pass
        finally:
            conn.close()
    if not _MEMORY_ITINERARIES:
        for seed in AI_ITINERARY_SEED_ROWS:
            _MEMORY_ITINERARIES.append(_format_row(seed))
    return sorted(_MEMORY_ITINERARIES, key=lambda x: -x['id'])


def _get_itinerary(connect, item_id: int) -> dict | None:
    for item in _list_itineraries(connect):
        if item['id'] == item_id:
            return item
    return None


def _build_deterministic_plan(destination: str, origin: str, days: int, preferences: str) -> dict:
    days = max(1, min(14, int(days)))
    pref_text = preferences.strip()
    dest_clean = destination.strip()
    guide = GUIDE_BY_CITY.get(dest_clean)
    if guide is None:
        for city_name, g in GUIDE_BY_CITY.items():
            if city_name in dest_clean or dest_clean in city_name:
                guide = g
                break

    # Preference tags
    tags = [f'{days}日定制']
    pref_note = ''
    if any(k in pref_text for k in ('亲子', '带娃', '孩子', '小孩')):
        tags.append('亲子友好')
        pref_note = '已为您放缓行程步调，优先安排互动乐园、动物/科技场馆及地铁直达点位。'
    elif any(k in pref_text for k in ('美食', '吃货', '小吃', '火锅', '早茶')):
        tags.append('寻味美食')
        pref_note = '已为您在每日午晚餐穿插口碑老字号与本地夜市，深度打卡地道风味。'
    elif any(k in pref_text for k in ('摄影', '拍照', '日落', '夜景')):
        tags.append('出片打卡')
        pref_note = '已避开逆光时段，重点锁定黄金日落与城市地标亮灯机位。'
    elif any(k in pref_text for k in ('省钱', '性价比', '穷游', '经济')):
        tags.append('高性价比')
        pref_note = '已优先安排免费开放地标与轨道交通串联，精控住宿与餐饮开销。'
    elif any(k in pref_text for k in ('慢节奏', '休闲', '度假', '躺平')):
        tags.append('舒缓慢游')
        pref_note = '每日精选2-3处核心体验，预留充足下午茶与酒店休整时间。'
    else:
        tags.append('精选必去')
        tags.append('交通顺路')

    # Budget estimation
    economy = any(k in pref_text for k in ('省钱', '性价比', '经济'))
    luxury = any(k in pref_text for k in ('奢华', '五星', '高端', '豪华'))
    nightly_hotel = 320 if economy else (1180 if luxury else 560)
    daily_dining = 220 if economy else (480 if luxury else 320)
    transport_cost = 460 if origin in ('不限', '', dest_clean) else (
        280 if {origin, dest_clean} <= {'上海', '杭州', '南京', '苏州'} else 980
    )
    if any(k in dest_clean for k in ('日本', '东京', '大阪', '泰国', '新加坡', '巴厘岛', '欧洲')):
        transport_cost = 2600
    hotel_total = nightly_hotel * max(1, days - 1)
    dining_total = daily_dining * days
    total_budget = transport_cost + hotel_total + dining_total

    day_cards: list[dict] = []
    if guide is not None:
        base_days = guide['itinerary']
        foods = guide['foods']
        sights = guide['sights']
        for idx in range(days):
            if idx < len(base_days):
                src = base_days[idx]
                food_pick = foods[idx % len(foods)]
                day_cards.append({
                    'day': idx + 1,
                    'theme': src['title'],
                    'morning': src['morning'],
                    'noon': f"商圈口碑餐厅品尝当地特色：{food_pick}",
                    'afternoon': src['afternoon'],
                    'evening': src['evening'],
                    'transit': f"建议优先乘坐{guide['city']}地铁及网约车接驳，景点动线顺路省时",
                    'est_cost': int(round(total_budget / days)),
                })
            else:
                sight = sights[idx % len(sights)]
                food_pick = foods[idx % len(foods)]
                day_cards.append({
                    'day': idx + 1,
                    'theme': f"{guide['city']}深度探索 · {sight['name']}与周边慢游",
                    'morning': f"深度打卡 {sight['name']}（{sight['tag']}），避开人流悠闲游览",
                    'noon': f"周边特色小馆品尝 {food_pick}，体验地道市井烟火",
                    'afternoon': f"自由漫步{guide['city']}文创街区或博物馆，选购特色伴手礼",
                    'evening': f"欣赏{guide['city']}夜色或享酒店舒缓晚间时光",
                    'transit': '市内地铁与步行结合，行程轻松自由',
                    'est_cost': int(round(total_budget / days)),
                })
        summary = f"围绕「{guide['city']}」为您规划{days}日精华路线：{guide['tagline']}。"
        if pref_note:
            summary += ' ' + pref_note
        elif pref_text:
            summary += f' 已结合您的偏好「{pref_text[:60]}」优化每日节奏。'
    else:
        generic_themes = [
            f'{dest_clean}核心地标初印象与城市夜景',
            f'{dest_clean}人文历史与自然风光深度游',
            f'{dest_clean}地道市井烟火、美食与文创漫步',
            f'{dest_clean}周边秘境休闲一日游',
            f'{dest_clean}轻松慢游、伴手礼采买与返程',
        ]
        for idx in range(days):
            theme = generic_themes[idx % len(generic_themes)]
            day_cards.append({
                'day': idx + 1,
                'theme': theme,
                'morning': f"前往{dest_clean}最具代表性的热门景点/历史街区，趁早享受清净游览体验",
                'noon': f"打卡{dest_clean}人气本地餐厅，品尝当地招牌风味菜肴",
                'afternoon': f"串联{dest_clean}自然观景台、特色博物馆或人气商业街区深度逛拍",
                'evening': f"感受{dest_clean}璀璨夜景与夜间美食市集，放松身心",
                'transit': f"推荐结合{dest_clean}轨道交通/打车顺路游览，减少折返耗时",
                'est_cost': int(round(total_budget / days)),
            })
        summary = f"为您智能规划「{dest_clean}」{days}日精选行程，兼顾经典地标、地道美食与顺路交通动线。"
        if pref_note:
            summary += ' ' + pref_note
        elif pref_text:
            summary += f' 已融入您的偏好要求「{pref_text[:60]}」。'

    return {
        'summary': summary,
        'tags': tags,
        'budget': {
            'transport': transport_cost,
            'hotel': hotel_total,
            'dining_tickets': dining_total,
            'total': total_budget,
        },
        'days': day_cards,
    }


def _match_destinations(keyword: str) -> list[dict]:
    kw = (keyword or '').strip().lower()
    if not kw:
        return DESTINATIONS[:8]
    hits = []
    for item in DESTINATIONS:
        name_l = item['name'].lower()
        hay = f"{name_l} {item['region'].lower()} {item['tag'].lower()} {item['aliases'].lower()}"
        if kw in name_l:
            hits.append((0, item))
        elif kw in hay:
            hits.append((1, item))
    hits.sort(key=lambda x: x[0])
    return [x[1] for x in hits[:8]]


def _render_suggestions_html(keyword: str, matches: list[dict]) -> str:
    if not matches:
        return render_template('capture-ai-empty.html', destination=keyword, preferences='')
    items_html = []
    for item in matches:
        name = escape(item['name'])
        region = escape(item['region'])
        tag = escape(item['tag'])
        rec_days = escape(item['rec_days'])
        items_html.append(
            f'<button type="button" class="ai-suggest-item" data-dest="{name}">'
            f'<div class="ai-suggest-main"><strong>{name}</strong>'
            f'<span class="ai-suggest-region">{region}</span></div>'
            f'<div class="ai-suggest-sub">{tag} · 建议 {rec_days}</div>'
            f'</button>'
        )
    return (
        '<div class="SearchBarBox_searchPop__rGLzg ai-suggest-pop" id="ai-live-suggestions">'
        '<div class="ai-suggest-list">' + ''.join(items_html) + '</div></div>'
    )


def install(app, connect=None):
    @app.get('/ai-planner')
    @app.get('/webapp/tripmap/tripplanner')
    def ai_planner():
        state = request.args.get('panel') or request.args.get('state', 'entry')
        if state not in ['entry', 'preferences', 'dates', 'calendar', 'empty', 'departure', 'validation', 'selected']:
            return jsonify({'status': 'unknown_state'}), 404
        days = request.args.get('days', '3')
        days = days if not days or (days.isdigit() and 1 <= int(days) <= 90) else '3'
        month = request.args.get('month', '')
        month = month if month.isdigit() and 1 <= int(month) <= 12 else ''
        date_label = (month + '月的任意日期' + ('(' + days + ' 天）' if days else '')) if month else (days + ' 天')
        try:
            start = date_cls = datetime.date.fromisoformat(request.args.get('start', ''))
            end = datetime.date.fromisoformat(request.args.get('end', ''))
            if start <= end:
                weekdays = '一二三四五六日'
                def label(value):
                    return f'{value.month}月{value.day}日 周{weekdays[value.weekday()]}'
                date_label = f'{label(start)} - {label(end)} ({(end - start).days + 1} 天)'
                days = str((end - start).days + 1)
        except ValueError:
            pass

        origin = (request.args.get('origin') or session.get('ai_origin') or '不限').strip()[:24]
        destination = (request.args.get('destination') or '').strip()[:40]
        saved = _list_itineraries(connect)
        active_id = request.args.get('itinerary_id', '')
        active_itinerary = None
        if active_id.isdigit():
            active_itinerary = next((it for it in saved if it['id'] == int(active_id)), None)

        return render_template(
            'capture-ai-' + state + '.html',
            destination=destination,
            origin=origin,
            preferences=session.get('ai_preferences', ''),
            days=days or '3',
            date_label=date_label,
            saved_itineraries=saved,
            active_itinerary=active_itinerary,
        )

    @app.post('/api/ai-planner/preferences')
    def ai_preferences():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or not isinstance(payload.get('text'), str):
            return jsonify({'status': 'invalid'}), 400
        if len(payload['text']) > 1000:
            return jsonify({'status': 'invalid'}), 400
        session['ai_preferences'] = payload['text']
        return jsonify({'status': 'saved'})

    @app.post('/api/ai-planner/origin')
    def ai_origin():
        payload = request.get_json(silent=True) or {}
        origin = str(payload.get('origin') or '不限').strip()[:24]
        session['ai_origin'] = origin
        return jsonify({'status': 'saved', 'origin': origin})

    @app.get('/api/ai-planner/suggestions')
    def ai_suggestions():
        keyword = (request.args.get('destination') or request.args.get('q') or '').strip()[:60]
        matches = _match_destinations(keyword)
        wants_json = request.args.get('format') == 'json' or (
            'application/json' in (request.headers.get('Accept') or '')
            and 'text/html' not in (request.headers.get('Accept') or '')
        )
        if wants_json:
            return jsonify({
                'query': keyword,
                'count': len(matches),
                'suggestions': [
                    {
                        'name': m['name'],
                        'region': m['region'],
                        'tag': m['tag'],
                        'rec_days': m['rec_days'],
                        'slug': m['slug'],
                    }
                    for m in matches
                ],
            })
        return _render_suggestions_html(keyword, matches)

    @app.post('/api/ai-planner/generate')
    def ai_generate():
        payload = request.get_json(silent=True) or {}
        destination = str(payload.get('destination') or '').strip()[:40]
        if not destination:
            return jsonify({'status': 'error', 'message': '请输入一个目的地'}), 400
        origin = str(payload.get('origin') or session.get('ai_origin') or '不限').strip()[:24]
        raw_days = payload.get('days', 3)
        try:
            days = max(1, min(14, int(raw_days)))
        except (TypeError, ValueError):
            days = 3
        date_label = str(payload.get('date_label') or f'{days} 天').strip()[:48]
        preferences = str(payload.get('preferences') or session.get('ai_preferences') or '').strip()[:1000]
        if preferences:
            session['ai_preferences'] = preferences

        plan = _build_deterministic_plan(destination, origin, days, preferences)
        title = f'{destination}{days}日AI定制行程'
        created_at = datetime.datetime(2026, 11, 4, 9, 30).strftime('%Y-%m-%d %H:%M')
        budget_total = int(plan['budget']['total'])
        plan_json = json.dumps(plan, ensure_ascii=False)

        saved_item = None
        conn = _get_connection(connect)
        if conn is not None:
            try:
                _ensure_ai_table(conn)
                cur = conn.execute(
                    '''
                    INSERT INTO ai_itineraries (
                        title, origin, destination, days, date_label,
                        preferences, budget_estimate, plan_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''',
                    (title, origin, destination, days, date_label, preferences, budget_total, plan_json, created_at),
                )
                conn.commit()
                new_id = cur.lastrowid
                row = conn.execute('SELECT * FROM ai_itineraries WHERE id = ?', (new_id,)).fetchone()
                if row:
                    saved_item = _format_row(dict(row))
            except sqlite3.Error:
                saved_item = None
            finally:
                conn.close()

        if saved_item is None:
            existing = _list_itineraries(None)
            next_id = (max((x['id'] for x in existing), default=0)) + 1
            saved_item = _format_row({
                'id': next_id,
                'title': title,
                'origin': origin,
                'destination': destination,
                'days': days,
                'date_label': date_label,
                'preferences': preferences,
                'budget_estimate': budget_total,
                'plan': plan,
                'created_at': created_at,
            })
            _MEMORY_ITINERARIES.append(saved_item)

        return jsonify({'status': 'ok', 'itinerary': saved_item})

    @app.get('/api/ai-planner/itineraries')
    def ai_list_itineraries():
        return jsonify({'itineraries': _list_itineraries(connect)})

    @app.delete('/api/ai-planner/itineraries/<int:item_id>')
    def ai_delete_itinerary(item_id: int):
        deleted = False
        conn = _get_connection(connect)
        if conn is not None:
            try:
                exists = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ai_itineraries'"
                ).fetchone()
                if exists:
                    cur = conn.execute('DELETE FROM ai_itineraries WHERE id = ?', (item_id,))
                    conn.commit()
                    deleted = cur.rowcount > 0
            except sqlite3.Error:
                pass
            finally:
                conn.close()

        global _MEMORY_ITINERARIES
        before = len(_MEMORY_ITINERARIES)
        _MEMORY_ITINERARIES = [it for it in _MEMORY_ITINERARIES if it['id'] != item_id]
        if len(_MEMORY_ITINERARIES) < before:
            deleted = True
        if not deleted:
            return jsonify({'status': 'not_found'}), 404
        return jsonify({'status': 'deleted', 'id': item_id})

    @app.get('/ai-planner/itinerary/<int:item_id>')
    def ai_itinerary_detail(item_id: int):
        itinerary = _get_itinerary(connect, item_id)
        if itinerary is None:
            abort(404)
        return render_template('ai_planner_result.html', itinerary=itinerary)
