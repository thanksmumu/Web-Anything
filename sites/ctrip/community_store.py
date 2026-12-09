from __future__ import annotations

import datetime
import json
import sqlite3

COMMUNITY_POST_META = {
    'shanghai': {
        'author': 'YoYo_旅拍日记',
        'avatar': '/assets/community/abd4ed84a2188ae22a43127e.jpg',
        'time_label': '1天前',
        'base_likes': 1428,
        'title': '上海2日深度实测：迪士尼早享卡+外滩夜景太丝滑了',
        'prose': '在携程订了早享卡套票7点半刷身份证入园，直冲疯狂动物城只排15分钟👍 晚上顺路去外滩和东方明珠看江景，路线衔接特别舒服！',
        'body': [
            'Day 1 上午强烈建议直接在携程提前锁定迪士尼早享卡，7:30 刷身份证进园，第一时间冲疯狂动物城与创极速光轮，实测排队都不超过 15 分钟，比常规入园省下近 2 小时。',
            '中午在宝藏湾附近错峰用餐后，下午看 15:45 花车巡游 + 加勒比海盗，傍晚 18:30 坐地铁 11 号线转 2 号线直达陆家嘴与外滩，刚好接上 19:00 整点亮灯！',
            'Day 2 睡到自然醒去武康路与安福路 Citywalk，午后登东方明珠或乘十六铺码头黄浦江游船，晚上选静安寺/南京西路商圈酒店，次日去虹桥机场或虹桥火车站都很方便。',
        ],
        'photos': [
            '/assets/vacations/a93890ddd46416f85271621c.jpg',
            '/assets/guides/cd1373ec159c294d3bcdd35f.jpg',
            '/assets/guides/6f758da52be4a76a858dd781.jpg',
        ],
    },
    'beijing': {
        'author': '阿嘎日',
        'avatar': '/assets/community/6bf65136b5160eb64872f4f4.jpg',
        'time_label': '2天前',
        'base_likes': 986,
        'title': '北京3日精华实测：故宫红墙与环球影城一篇搞定',
        'prose': '提前在携程订好故宫上午场+国贸地铁口酒店，步行5分钟就能进站。上午逛完故宫顺路爬景山看中轴线日落，第二天一整天泡环球影城！',
        'body': [
            '故宫强烈推荐约上午 8:30 第一批，午门进园后直奔太和殿与珍宝馆，趁旅行团还没铺开拍红墙大片；出神武门对面就是景山公园，花 15 分钟登万春亭俯瞰整片紫禁城琉璃瓦。',
            '住宿推荐国贸 CBD 或王府井地铁沿线，支持当日 18:00 前免费取消，商旅出差也能一键导出电子报销单。',
            '环球影城建议买提前入园卡，一进园先刷哈利波特禁忌之旅与变形金刚火种源争夺战，傍晚灯光下的霍格沃茨城堡拍照绝美！',
        ],
        'photos': [
            '/assets/community/32366c0db9f16f62ab3339f9.jpg',
            '/assets/guides/87ed823e04f243a45fc5f60a.jpg',
            '/assets/hotels/08624dbe1f5648b693bcc002.jpg',
        ],
    },
    'hangzhou': {
        'author': '江畔小橘子',
        'avatar': '/assets/community/8adad589b9339cb6d3084d5d.jpg',
        'time_label': '2天前',
        'base_likes': 764,
        'title': '杭州秋色天花板：杨公堤梧桐骑行+西湖游船慢游',
        'prose': '十一月的西湖完全不晒！早上8点骑行杨公堤，阳光透过金色梧桐叶洒在湖面上太治愈了。下午坐手摇船去三潭印月，晚上在河坊街吃片儿川！',
        'body': [
            '高铁从上海虹桥到杭州东只要 45 分钟，强烈推荐周末轻装来一趟西湖环线：上午从断桥残雪沿白堤骑到孤山、杨公堤，一路梧桐落叶像电影画面。',
            '午后在花港观鱼码头乘摇橹船避开主航道人群，慢悠悠划过茅家埠与浴鹄湾，秋日微风配龙井茶太惬意。',
            '如果时间充裕，第二天可以去灵隐寺与法喜寺祈福，或者直接租车 1 小时去莫干山住一晚山野民宿。',
        ],
        'photos': [
            '/assets/guides/7423a63a4da727a711001f11.jpg',
            '/assets/vacations/1f11635947ea5cea17224b93.jpg',
            '/assets/vacations/6338aeeed2cb36c96aca63d8.jpg',
        ],
    },
    'chengdu': {
        'author': '山野追风客',
        'avatar': '/assets/vacations/e99a77dae62c4499fe332a1a.jpg',
        'time_label': '3天前',
        'base_likes': 852,
        'title': '成都3天2晚吃喝躺平攻略：看花花+人民公园喝盖碗茶',
        'prose': '早起7:30冲熊猫基地南门终于看到了干饭中的花花！下午回市区人民公园鹤鸣茶社晒太阳掏耳朵，晚上去建设路和魁星楼街炫串串火锅！',
        'body': [
            '熊猫基地一定要买上午早场票并从南门入园，直奔 6 号别墅看花花，9 点前大熊猫最活跃；逛完顺路坐地铁去文殊院喝一碗甜水面。',
            '成都最迷人的是松弛感：下午在人民公园鹤鸣茶社点一杯 20 元碧潭飘雪，吹着秋风发呆两小时；傍晚去宽窄巷子、太古里拍裸眼 3D 大屏。',
            '美食认准社区老火锅与钟水饺、蛋烘糕，住宿选春熙路或太古里周边步行即可串联全城夜生活。',
        ],
        'photos': [
            '/assets/guides/50790037cf18b767002b75f4.jpg',
            '/assets/vacations/6338aeeed2cb36c96aca63d8.jpg',
            '/assets/guides/7423a63a4da727a711001f11.jpg',
        ],
    },
    'sanya': {
        'author': '珊珊爱旅游吖',
        'avatar': '/assets/community/abd4ed84a2188ae22a43127e.jpg',
        'time_label': '1天前',
        'base_likes': 1608,
        'title': '12.1 三亚旅游现状：看完这篇再决定来不来！',
        'prose': '实拍亚龙湾和太阳湾公路，27℃晴天海水蓝到发光！旺季前海景房性价比超高，直接含双早和免税店接驳巴士，躺平看海太爽了。',
        'body': [
            '现在的三亚白天 26~28℃，完全不闷热，海风吹着超级舒服！亚龙湾和海棠湾的一线海景度假酒店价格比春节便宜一半以上，很多房型含双早+旅拍+亚特兰蒂斯水世界套票。',
            '强烈推荐在携程租一辆敞篷小车自驾太阳湾公路，左侧青山右侧玻璃海，下午 4 点光线最出片。',
            '吃海鲜去第一市场或林旺夜市明码标价加工，清补凉和糟粕醋火锅必点；离岛前记得留半天逛三亚国际免税城！',
        ],
        'photos': [
            '/assets/community/e42b8776d7157cb7b1b08f30.jpg',
            '/assets/vacations/128185c3e550ae98bf22ec7e.jpg',
            '/assets/vacations/cfd6e8226a278ea0e70cf27d.jpg',
        ],
    },
    'xian': {
        'author': '长安寻味记',
        'avatar': '/assets/community/6bf65136b5160eb64872f4f4.jpg',
        'time_label': '3天前',
        'base_likes': 915,
        'title': '西安3日梦回盛唐：兵马俑避坑+大唐不夜城夜游路线',
        'prose': '上午约了金牌讲解逛秦始皇兵马俑，听完历史震撼到说不出话！傍晚登西安城墙看夕阳，夜里穿汉服逛大唐不夜城和大雁塔灯会！',
        'body': [
            '兵马俑距离市区约 1 小时车程，建议直接在携程订「门票+往返直通车+专业讲解」组合，一二三号坑按顺序参观体验提升十倍。',
            '市区精华集中在大雁塔与城墙沿线：17:00 从永宁门登城墙骑行半圈看古城日落，19:30 去大唐不夜城看盛唐密盒与不倒翁演出。',
            '碳水爱好者必打卡洒金桥肉夹馍、葫芦头泡馍与 Biangbiang 面，人均 30 元吃到扶墙！',
        ],
        'photos': [
            '/assets/community/440dc8859b0111288569fb55.jpg',
            '/assets/community/071c8c026b6e60c7f691792f.jpg',
            '/assets/community/63dce311901b47378c7b85a8.jpg',
        ],
    },
    'xiamen': {
        'author': '鼓浪听涛',
        'avatar': '/assets/community/8adad589b9339cb6d3084d5d.jpg',
        'time_label': '4天前',
        'base_likes': 642,
        'title': '厦门慢生活48小时：鼓浪屿轮渡+环岛路日落骑行',
        'prose': '在携程提前锁定了厦鼓码头8:30船票，避开人流逛完最美转角和日光岩，傍晚去黄厝海滩和沙坡尾喝手冲咖啡看橘子海日落！',
        'body': [
            '去鼓浪屿一定要提前在携程买好邮轮中心厦鼓码头到三丘田码头的往返船票，上岛后别只走龙头路主街，钻进小巷看百年老别墅和三角梅墙最有味道。',
            '下午坐钟鼓索道俯瞰整座鹭岛山海风光，17:00 在环岛路音乐广场到黄厝海滩一路骑行追日落。',
            '美食推荐八市海鲜、沙茶面、花生汤和姜母鸭，住中山路或曾厝垵交通都很方便。',
        ],
        'photos': [
            '/assets/vacations/cfd6e8226a278ea0e70cf27d.jpg',
            '/assets/community/1ab4397b65ccbebc91d33851.jpg',
            '/assets/vacations/128185c3e550ae98bf22ec7e.jpg',
        ],
    },
    'guangzhou': {
        'author': '广府早茶君',
        'avatar': '/assets/vacations/e99a77dae62c4499fe332a1a.jpg',
        'time_label': '4天前',
        'base_likes': 718,
        'title': '广州周末吃喝指南：老西关一盅两件+珠江夜游小蛮腰',
        'prose': '早上8点钻进荔湾老字号喝虾饺红米肠早茶，午后逛永庆坊与沙面欧式建筑，晚上坐珠江游船近距离看广州塔灯光秀！',
        'body': [
            '来广州第一件事就是叹早茶！点都德、陶陶居和泮溪酒家的虾饺皇、红米肠、艇仔粥闭眼点不踩雷，喝完早茶步行逛永庆坊粤剧艺术博物馆与李小龙祖居。',
            '下午在沙面岛树荫下喝一杯手冲咖啡拍照，傍晚乘珠江游船或登广州塔 450 米观景台看城市天际线亮灯。',
            '带娃家庭第二天强烈推荐去广州长隆野生动物世界，坐小火车穿越五大洲动物区超惊喜！',
        ],
        'photos': [
            '/assets/hotels/2442da03cf8fe5d596a63cc8.jpg',
            '/assets/community/6455805f8038ae3ca9050077.jpg',
            '/assets/guides/cd1373ec159c294d3bcdd35f.jpg',
        ],
    },
}

BUDDY_LISTINGS = [
    {'name': '林小雨', 'city': '上海', 'text': '11月上海出差+周末，想约搭子傍晚一起逛外滩、拼专车去虹桥机场～', 'date': '11月06日-11月08日'},
    {'name': '陈博', 'city': '北京', 'text': '已买故宫上午场和环球影城早享票，找1-2位爱拍照的搭子AA拼车！', 'date': '11月10日-11月12日'},
    {'name': '江畔小橘子', 'city': '杭州', 'text': '杨公堤梧桐环湖骑行+西湖游船，节奏轻松随性，欢迎同路人～', 'date': '11月14日-11月15日'},
    {'name': '珊珊爱旅游吖', 'city': '三亚', 'text': '太阳湾自驾+亚龙湾出海浮潜，已定海景房可拼车分摊油费！', 'date': '11月18日-11月21日'},
]


def safe_json(raw, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return default


def ensure_community_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        '''
        CREATE TABLE IF NOT EXISTS community_likes (
            slug TEXT PRIMARY KEY,
            liked INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        )
        '''
    )
    conn.execute(
        '''
        CREATE TABLE IF NOT EXISTS community_follows (
            author TEXT PRIMARY KEY,
            followed INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        )
        '''
    )
    conn.execute(
        '''
        CREATE TABLE IF NOT EXISTS community_comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL,
            author TEXT NOT NULL,
            avatar TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        '''
    )
    conn.execute(
        '''
        CREATE TABLE IF NOT EXISTS community_trip_asks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author TEXT NOT NULL,
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        '''
    )
    cnt = int(conn.execute('SELECT COUNT(*) FROM community_comments').fetchone()[0])
    if cnt == 0:
        seed_cmts = [
            ('shanghai', '旅友小陈', '/assets/community/6bf65136b5160eb64872f4f4.jpg', '照着这篇买了早享卡，疯狂动物城真的只排了12分钟，太香了！', '2026-11-03 19:20'),
            ('shanghai', '林小雨', '/assets/community/8adad589b9339cb6d3084d5d.jpg', '外滩19点亮灯那刻太震撼，十六铺夜游船票建议提前一天订。', '2026-11-04 08:15'),
            ('beijing', '行者阿明', '/assets/community/abd4ed84a2188ae22a43127e.jpg', '故宫上午场+景山俯瞰的衔接太丝滑了，避开了人潮高峰！', '2026-11-03 15:40'),
            ('beijing', '丸子爱旅行', '/assets/vacations/e99a77dae62c4499fe332a1a.jpg', '环球影城早享卡值回票价，禁忌之旅连刷两遍。', '2026-11-04 07:50'),
            ('hangzhou', '江南听雨', '/assets/community/6bf65136b5160eb64872f4f4.jpg', '11月杨公堤梧桐真的绝美，租电车绕西湖一圈非常舒服。', '2026-11-03 16:10'),
            ('chengdu', '熊猫控小葵', '/assets/community/8adad589b9339cb6d3084d5d.jpg', '早上7:30冲南门真的看到了干饭的花花，攻略太实用了！', '2026-11-03 11:30'),
            ('sanya', '海风轻拂', '/assets/community/abd4ed84a2188ae22a43127e.jpg', '太阳湾公路自驾视野无敌，蜈支洲岛海水像果冻一样。', '2026-11-03 20:05'),
        ]
        conn.executemany(
            'INSERT INTO community_comments (slug, author, avatar, content, created_at) VALUES (?, ?, ?, ?, ?)',
            seed_cmts,
        )
    ask_cnt = int(conn.execute('SELECT COUNT(*) FROM community_trip_asks').fetchone()[0])
    if ask_cnt == 0:
        conn.execute(
            'INSERT INTO community_trip_asks (author, question, answer, created_at) VALUES (?, ?, ?, ?)',
            (
                '东**日',
                '「上海迪士尼」早享卡值不值得买？',
                '非常值得！7:30 刷身份证提前入园，可先冲疯狂动物城与创极速光轮，实测省下 1.5~2 小时排队。',
                '2026-11-04 08:30',
            ),
        )
    conn.commit()


def enrich_guide_post(g: dict, idx: int, liked_set: set, followed_set: set, cmt_counts: dict) -> dict:
    fallback_avatars = [
        '/assets/community/abd4ed84a2188ae22a43127e.jpg',
        '/assets/community/6bf65136b5160eb64872f4f4.jpg',
        '/assets/community/8adad589b9339cb6d3084d5d.jpg',
        '/assets/vacations/e99a77dae62c4499fe332a1a.jpg',
    ]
    fallback_authors = ['YoYo_旅拍日记', '阿嘎日', '江畔小橘子', '山野追风客', '城市漫步家', '海岛日记本', '长安寻味记', '鼓浪听涛']
    meta = COMMUNITY_POST_META.get(g['slug'])
    g['highlights'] = safe_json(g.get('highlights_json'), [])
    g['sights'] = safe_json(g.get('sights_json'), [])
    g['itinerary'] = safe_json(g.get('itinerary_json'), [])
    g['foods'] = safe_json(g.get('foods_json'), [])
    g['tips'] = safe_json(g.get('tips_json'), [])
    author = meta['author'] if meta else fallback_authors[idx % len(fallback_authors)]
    base_likes = meta['base_likes'] if meta else (380 + idx * 72)
    is_liked = g['slug'] in liked_set
    g['post_author'] = author
    g['post_avatar'] = meta['avatar'] if meta else fallback_avatars[idx % len(fallback_avatars)]
    g['post_time'] = meta['time_label'] if meta else f'{idx + 1}天前'
    g['post_title'] = meta['title'] if meta else f"{g['city']}深度实测：{g['tagline']}"
    g['post_prose'] = meta['prose'] if meta else (g.get('summary') or f"在携程提前订好了{g['city']}门票与酒店，行程衔接非常顺心👍")
    g['post_body'] = meta['body'] if meta else [g['post_prose'], g.get('summary') or '建议提前在携程预订支持免费取消的酒店与早享门票。']
    g['post_photos'] = meta['photos'] if meta else [g['hero_image'], '/assets/guides/cd1373ec159c294d3bcdd35f.jpg', '/assets/guides/7423a63a4da727a711001f11.jpg']
    g['liked'] = is_liked
    g['likes_count'] = base_likes + (1 if is_liked else 0)
    g['followed'] = author in followed_set
    g['comment_count'] = int(cmt_counts.get(g['slug'], 0))
    return g


def load_community_feed(conn: sqlite3.Connection, city: str = '全部', tab: str = 'plaza', q: str = ''):
    ensure_community_tables(conn)
    raw_guides = [dict(r) for r in conn.execute('SELECT * FROM travel_guides ORDER BY review_count DESC').fetchall()]
    liked_set = {r['slug'] for r in conn.execute('SELECT slug FROM community_likes WHERE liked = 1').fetchall()}
    followed_set = {r['author'] for r in conn.execute('SELECT author FROM community_follows WHERE followed = 1').fetchall()}
    cmt_counts = {
        r['slug']: int(r['cnt'])
        for r in conn.execute('SELECT slug, COUNT(*) AS cnt FROM community_comments GROUP BY slug').fetchall()
    }
    asks = [dict(r) for r in conn.execute('SELECT * FROM community_trip_asks ORDER BY id DESC LIMIT 12').fetchall()]
    ordered = [g for g in raw_guides if g['city'] == '上海'] + [g for g in raw_guides if g['city'] != '上海']
    all_guides = [enrich_guide_post(g, idx, liked_set, followed_set, cmt_counts) for idx, g in enumerate(ordered)]

    filtered = []
    for g in all_guides:
        if city != '全部' and g['city'] != city:
            continue
        if tab == 'follow' and not g['followed']:
            continue
        if q:
            ql = q.lower()
            hay = f"{g['city']} {g['post_title']} {g['post_prose']} {g['post_author']} {g['tagline']}".lower()
            if ql not in hay:
                continue
        filtered.append(g)

    return {
        'guides': filtered,
        'all_guides': all_guides,
        'all_cities': ['全部'] + [g['city'] for g in all_guides],
        'trip_asks': asks,
        'buddies': BUDDY_LISTINGS,
    }


def load_community_detail(conn: sqlite3.Connection, slug: str):
    ensure_community_tables(conn)
    raw_guides = [dict(r) for r in conn.execute('SELECT * FROM travel_guides ORDER BY review_count DESC').fetchall()]
    liked_set = {r['slug'] for r in conn.execute('SELECT slug FROM community_likes WHERE liked = 1').fetchall()}
    followed_set = {r['author'] for r in conn.execute('SELECT author FROM community_follows WHERE followed = 1').fetchall()}
    cmt_counts = {
        r['slug']: int(r['cnt'])
        for r in conn.execute('SELECT slug, COUNT(*) AS cnt FROM community_comments GROUP BY slug').fetchall()
    }
    comments = [
        dict(r)
        for r in conn.execute(
            'SELECT id, slug, author, avatar, content, created_at FROM community_comments WHERE slug = ? ORDER BY id DESC',
            (slug,),
        ).fetchall()
    ]
    ordered = [g for g in raw_guides if g['city'] == '上海'] + [g for g in raw_guides if g['city'] != '上海']
    post = None
    related = []
    for idx, g in enumerate(ordered):
        enriched = enrich_guide_post(g, idx, liked_set, followed_set, cmt_counts)
        if g['slug'] == slug:
            post = enriched
        else:
            related.append(enriched)
    return post, comments, related[:4]


def create_unified_order(
    conn: sqlite3.Connection,
    *,
    kind: str,
    origin: str,
    destination: str,
    travel_date: str,
    passenger: str,
    total: float,
    title: str,
    subtitle: str,
    service_label: str,
    seat_label: str,
    phone: str = '13800138026',
    document: str = '310101199406182218',
    meta: dict | None = None,
    pay_method: str = 'wallet',
    source: str = 'pc',
) -> tuple[str, dict]:
    conn.execute('BEGIN IMMEDIATE')
    seq = int(conn.execute('SELECT COUNT(*) FROM orders').fetchone()[0]) + 1
    ident = f'CT26{seq:04d}'
    while conn.execute('SELECT 1 FROM orders WHERE id = ?', (ident,)).fetchone():
        seq += 1
        ident = f'CT26{seq:04d}'

    now_str = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    prof = conn.execute('SELECT wallet_balance, points FROM user_profile WHERE id = 1').fetchone()
    wallet_before = float(prof['wallet_balance']) if prof else 260.0
    wallet_deducted = 0.0
    actual_pay_label = '携程钱包余额'
    if pay_method == 'wallet' and wallet_before >= total:
        wallet_deducted = round(float(total), 2)
        conn.execute(
            'UPDATE user_profile SET wallet_balance = ROUND(MAX(0, wallet_balance - ?), 2), points = points + ? WHERE id = 1',
            (wallet_deducted, max(10, int(total // 10))),
        )
    else:
        actual_pay_label = '银行卡快捷支付'
        conn.execute(
            'UPDATE user_profile SET points = points + ? WHERE id = 1',
            (max(10, int(total // 10)),),
        )

    payload_meta = dict(meta or {})
    payload_meta.update({
        'source': source,
        'pay_method': actual_pay_label,
        'wallet_deducted': wallet_deducted,
        'phone': phone,
        'document': document,
        'service': service_label,
        'seat': seat_label,
    })

    timeline = f'{now_str} 创建订单（{"电脑端" if source == "pc" else "手机端"}）|{now_str} {actual_pay_label}支付 ¥{total:g} 成功并确认|{service_label} · {seat_label}'
    conn.execute(
        '''
        INSERT INTO orders (id, kind, origin, destination, travel_date, passenger, total, status, timeline, created_at, title, subtitle, meta_json, deleted)
        VALUES (?, ?, ?, ?, ?, ?, ?, '待出行', ?, ?, ?, ?, ?, 0)
        ''',
        (
            ident,
            kind,
            origin,
            destination,
            travel_date,
            passenger,
            round(float(total), 2),
            timeline,
            now_str,
            title,
            subtitle,
            json.dumps(payload_meta, ensure_ascii=False),
        ),
    )
    conn.execute(
        '''
        INSERT OR REPLACE INTO booking_details (order_id, service, seat, phone, document, trip, return_date)
        VALUES (?, ?, ?, ?, ?, 'oneway', '')
        ''',
        (ident, service_label, seat_label, phone, document),
    )
    conn.execute(
        '''
        INSERT INTO notifications (title, category, content, sent_at, is_read, order_id, deleted)
        VALUES (?, '订单提醒', ?, ?, 0, ?, 0)
        ''',
        (
            f'预订成功：{title}',
            f'订单 {ident} 已通过{actual_pay_label}支付 ¥{total:g} 并出票确认，出行日期 {travel_date}，祝您旅途愉快！',
            now_str,
            ident,
        ),
    )
    conn.commit()
    return ident, payload_meta
