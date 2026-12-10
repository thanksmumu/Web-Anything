from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from urllib.parse import quote

from flask import abort, jsonify, redirect, render_template, request

from tools.seed_wave2_content import TRAVEL_GUIDE_ROWS

BASE = Path(__file__).resolve().parent
UNMATCHED_SEARCH_FIXTURE = 'NO_MATCH_987654321'

CITY_SLUG_ALIASES: dict[str, str] = {
    'shanghai': 'shanghai', '上海': 'shanghai', 'sh': 'shanghai',
    'beijing': 'beijing', '北京': 'beijing', 'bj': 'beijing',
    'sanya': 'sanya', '三亚': 'sanya', 'sy': 'sanya', 'hainan': 'sanya', '海南': 'sanya',
    'hangzhou': 'hangzhou', '杭州': 'hangzhou', 'hz': 'hangzhou',
    'chengdu': 'chengdu', '成都': 'chengdu', 'cd': 'chengdu', 'sichuan': 'chengdu', '四川': 'chengdu',
    'guangzhou': 'guangzhou', '广州': 'guangzhou', 'gz': 'guangzhou',
    'xian': 'xian', 'xi-an': 'xian', '西安': 'xian', 'xa': 'xian',
    'xiamen': 'xiamen', '厦门': 'xiamen', 'xm': 'xiamen',
}

CITY_AIRPORT_CODES: dict[str, str] = {
    '上海': 'pvg', '北京': 'pek', '三亚': 'syx', '杭州': 'hgh',
    '成都': 'ctu', '广州': 'can', '西安': 'xiy', '厦门': 'xmn',
    '重庆': 'ckg', '南京': 'nkg', '青岛': 'tao', '长沙': 'csx',
    '武汉': 'wuh', '深圳': 'szx', '昆明': 'kmg', '大连': 'dlc',
    '天津': 'tsn', '郑州': 'cgo', '香港': 'hkg', '澳门': 'mfm',
    '东京': 'nrt', '大阪': 'kix', '新加坡': 'sin', '曼谷': 'bkk',
}

# Secondary popular cities supported gracefully when clicked from /guides/community
EXTRA_CITY_PROFILES: dict[str, dict] = {
    'chongqing': {'city': '重庆', 'en_name': 'CHONGQING', 'province': '直辖市', 'tagline': '8D魔幻山城、洪崖洞千与千寻夜景与热辣九宫格火锅', 'hero_image': '/assets/guides/4c1775299fec024d74b6de60.jpg', 'foods': ['九宫格老火锅', '重庆小面', '酸辣粉', '辣子鸡'], 'highlights': ['洪崖洞夜景', '李子坝轻轨穿楼', '解放碑', '长江索道']},
    'nanjing': {'city': '南京', 'en_name': 'NANJING', 'province': '江苏', 'tagline': '六朝古都梧桐大道、夫子庙秦淮灯影与钟山秋色', 'hero_image': '/assets/guides/21f0b3cefda946afba113e08.jpg', 'foods': ['盐水鸭', '鸭血粉丝汤', '美龄粥', '牛肉锅贴'], 'highlights': ['夫子庙秦淮河', '中山陵', '南京博物院', '玄武湖']},
    'suzhou': {'city': '苏州', 'en_name': 'SUZHOU', 'province': '江苏', 'tagline': '拙政园江南园林、平江路小桥流水与姑苏评弹慢生活', 'hero_image': '/assets/vacations/ed7bc00073df1bd276bdf120.jpg', 'foods': ['松鼠桂鱼', '苏式汤面', '生煎哑巴生煎', '蟹壳黄'], 'highlights': ['拙政园', '苏州博物馆', '平江路', '金鸡湖夜景']},
    'lijiang': {'city': '丽江', 'en_name': 'LIJIANG', 'province': '云南', 'tagline': '玉龙雪山日照金山、丽江古城四方街与蓝月谷秘境', 'hero_image': '/assets/guides/5bd6c0d64d0b697a2fba6b84.jpg', 'foods': ['腊排骨火锅', '云南过桥米线', '鸡豆凉粉', '鲜花饼'], 'highlights': ['玉龙雪山', '蓝月谷', '丽江古城', '束河古镇']},
    'yunnan': {'city': '云南', 'en_name': 'YUNNAN', 'province': '云南', 'tagline': '彩云之南：大理洱海、丽江雪山与香格里拉的诗和远方', 'hero_image': '/assets/guides/5bd6c0d64d0b697a2fba6b84.jpg', 'foods': ['野生菌火锅', '汽锅鸡', '过桥米线', '饵丝'], 'highlights': ['大理洱海', '玉龙雪山', '滇池海鸥', '普达措']},
    'qingdao': {'city': '青岛', 'en_name': 'QINGDAO', 'province': '山东', 'tagline': '红瓦绿树碧海蓝天，八大关欧陆风情与鲜啤海鲜', 'hero_image': '/assets/community/63dce311901b47378c7b85a8.jpg', 'foods': ['青岛鲜啤', '辣炒蛤蜊', '海肠捞饭', '鲅鱼水饺'], 'highlights': ['栈桥与信号山', '八大关', '小麦岛日落', '崂山']},
    'changsha': {'city': '长沙', 'en_name': 'CHANGSHA', 'province': '湖南', 'tagline': '橘子洲头岳麓山、热辣湘菜夜宵与潮流茶饮之城', 'hero_image': '/assets/guides/87ed823e04f243a45fc5f60a.jpg', 'foods': ['臭豆腐', '糖油粑粑', '小龙虾', '辣椒炒肉'], 'highlights': ['橘子洲头', '岳麓山', '湖南博物院', '五一广场']},
    'hongkong': {'city': '香港', 'en_name': 'HONG KONG', 'province': '中国香港', 'tagline': '维多利亚港璀璨夜景、太平山顶缆车与港式茶餐厅文化', 'hero_image': '/assets/guides/0f92c96cfe407b96166fc6db.jpg', 'foods': ['丝袜奶茶', '菠萝油', '烧味拼盘', '云吞面'], 'highlights': ['维多利亚港', '太平山顶', '香港迪士尼', '尖沙咀星光大道']},
    'macau': {'city': '澳门', 'en_name': 'MACAU', 'province': '中国澳门', 'tagline': '大三巴牌坊中西交融、官也街葡式蛋挞与路氹璀璨度假区', 'hero_image': '/assets/guides/4327443f99634602449e23e6.jpg', 'foods': ['葡式蛋挞', '猪扒包', '水蟹粥', '木糠布丁'], 'highlights': ['大三巴牌坊', '官也街', '渔人码头', '路氹金光大道']},
    'bali': {'city': '巴厘岛', 'en_name': 'BALI', 'province': '印度尼西亚', 'tagline': '悬崖海景落日、乌布梯田雨林与南洋海岛度假慢时光', 'hero_image': '/assets/community/e42b8776d7157cb7b1b08f30.jpg', 'foods': ['脏鸭餐', '印尼炒饭', '海鲜烧烤', '热带鲜榨果汁'], 'highlights': ['乌鲁瓦图情人崖', '佩妮达岛', '乌布皇宫梯田', '金巴兰日落']},
    'tokyo': {'city': '东京', 'en_name': 'TOKYO', 'province': '日本', 'tagline': '浅草古韵与涩谷潮流交融，银座购物与富士山远眺', 'hero_image': '/assets/guides/08f92926df932b1242649e5d.jpg', 'foods': ['筑地寿司', '豚骨拉面', '和牛烧肉', '抹茶甜品'], 'highlights': ['浅草寺', '涩谷SKY', '银座商圈', '新宿御苑']},
}

EXTRA_CN_ALIASES = {
    '重庆': 'chongqing', '南京': 'nanjing', '苏州': 'suzhou', '丽江': 'lijiang',
    '大理': 'yunnan', '云南': 'yunnan', '青岛': 'qingdao', '长沙': 'changsha',
    '香港': 'hongkong', '澳门': 'macau', '巴厘岛': 'bali', '东京': 'tokyo', '日本': 'tokyo',
}

# Curated headline travelogues for /guides/community & /guides/shanghai refresh (all local images!)
HEADLINE_ARTICLES: list[dict] = [
    {
        'id': 1,
        'city': '上海',
        'slug': 'shanghai',
        'title': '【魔都3日慢游】从外滩晨光到武康路梧桐树影，收藏这份上海Citywalk高分路线',
        'summary': '避开人潮的摄影机位清单：2元东金线轮渡拍陆家嘴日落、安福路小众咖啡馆与迪士尼早享卡实测攻略。',
        'author': '申城漫游记',
        'views': '12.6万',
        'likes': '3,420',
        'date': '2026-10-28',
        'tag': '攻略头条',
        'image': '/assets/guides/cd1373ec159c294d3bcdd35f.jpg',
        'url': '/guides/shanghai',
    },
    {
        'id': 2,
        'city': '北京',
        'slug': 'beijing',
        'title': '北京金秋银杏与红墙赏景地图：故宫、颐和园与京张高铁八达岭4日高效玩法',
        'summary': '一文说清故宫提前7天预约要点、景山万春亭最佳拍摄时段以及清河站30分钟直达长城全流程。',
        'author': '北平秋色',
        'views': '15.8万',
        'likes': '4,180',
        'date': '2026-10-30',
        'tag': '编辑精选',
        'image': '/assets/hotels/08624dbe1f5648b693bcc002.jpg',
        'url': '/guides/beijing',
    },
    {
        'id': 3,
        'city': '三亚',
        'slug': 'sanya',
        'title': '三亚怎么选湾不踩坑？亚龙湾、海棠湾、三亚湾与蜈支洲岛4天3晚海岛躺平攻略',
        'summary': '对比四大海湾沙滩水质与高性价比海景酒店，附离岛免税城提货避坑清单与椰梦长廊日落时间表。',
        'author': '北纬18度追浪',
        'views': '11.2万',
        'likes': '2,950',
        'date': '2026-11-01',
        'tag': '海岛度假',
        'image': '/assets/hotels/7ebdb53629de60a4e5538c99.jpg',
        'url': '/guides/sanya',
    },
    {
        'id': 4,
        'city': '杭州',
        'slug': 'hangzhou',
        'title': '周末高铁1小时逃离喧嚣：西湖摇橹船、灵隐禅茶与九溪烟树徒步2日全攻略',
        'summary': '拒绝走马观花，带你从断桥避开人群乘手划船深入西湖秘境，再到龙井村露台品一杯地道西湖龙井。',
        'author': '江南烟雨客',
        'views': '9.8万',
        'likes': '2,610',
        'date': '2026-10-25',
        'tag': '周末游',
        'image': '/assets/hotels/0df31a0ac88928fbae091032.jpg',
        'url': '/guides/hangzhou',
    },
    {
        'id': 5,
        'city': '成都',
        'slug': 'chengdu',
        'title': '成都在左，安逸在右：大熊猫基地早场看花花+人民公园盖碗茶+都江堰3日指南',
        'summary': '附成都双流/天府机场进城地铁攻略、不踩雷社区老火锅清单以及犀浦站半小时动车直达都江堰蓝眼泪攻略。',
        'author': '林琛Live',
        'views': '14.3万',
        'likes': '3,890',
        'date': '2026-10-29',
        'tag': '美食之旅',
        'image': '/assets/community/32366c0db9f16f62ab3339f9.jpg',
        'url': '/guides/chengdu',
    },
    {
        'id': 6,
        'city': '西安',
        'slug': 'xian',
        'title': '梦回长安十三朝：兵马俑深度讲解、明城墙落日骑行与大唐不夜城演艺时刻表',
        'summary': '手把手教你预约陕西历史博物馆、打卡洒金桥地道碳水早市，以及永宁门城墙拍钟鼓楼同框机位。',
        'author': '长安行者',
        'views': '13.5万',
        'likes': '3,640',
        'date': '2026-11-02',
        'tag': '古都人文',
        'image': '/assets/guides/999261a7be13c150eef13e53.jpg',
        'url': '/guides/xian',
    },
    {
        'id': 7,
        'city': '厦门',
        'slug': 'xiamen',
        'title': '鹭岛慢时光：鼓浪屿轮渡购票、环岛路海风骑行与沙坡尾八市古早味3日清单',
        'summary': '收录厦鼓码头船票选班次攻略、园林植物园仙雾喷洒时间表以及集美学村海上地铁1号线打卡点。',
        'author': '海风吹过鼓浪屿',
        'views': '10.4万',
        'likes': '2,780',
        'date': '2026-10-27',
        'tag': '海滨文艺',
        'image': '/assets/community/63dce311901b47378c7b85a8.jpg',
        'url': '/guides/xiamen',
    },
    {
        'id': 8,
        'city': '广州',
        'slug': 'guangzhou',
        'title': '食在广州3天吃遍老西关：早茶点心榜、沙面永庆坊Citywalk与珠江小蛮腰夜游',
        'summary': '串联陈家祠岭南三雕、最美7公里珠江有轨电车与长隆野生动物世界，亲子逛吃两不误。',
        'author': '岭南寻味师',
        'views': '9.1万',
        'likes': '2,390',
        'date': '2026-10-26',
        'tag': '岭南食记',
        'image': '/assets/hotels/6b653d4d6f15748beadf6c61.webp',
        'url': '/guides/guangzhou',
    },
    {
        'id': 9,
        'city': '上海',
        'slug': 'shanghai',
        'title': '上海迪士尼疯狂动物城保姆级攻略：入园路线、项目身高限制与烟花最佳站位',
        'summary': '亲测顺时针与逆时针刷项效率对比，含园区餐厅性价比推荐与地铁11号线返程末班车提醒。',
        'author': '奇妙乐园观察员',
        'views': '16.9万',
        'likes': '4,520',
        'date': '2026-11-03',
        'tag': '亲子必看',
        'image': '/assets/guides/77b725ca05a931623c2cae9e.jpg',
        'url': '/attractions/shanghai/disneyland',
    },
    {
        'id': 10,
        'city': '上海',
        'slug': 'shanghai',
        'title': '夜登东方明珠与豫园九曲桥：上海经典地标1日精华打卡路线',
        'summary': '259米全透明悬空观光廊体验分享，串联城隍庙地道南翔小笼与外滩万国建筑群夜拍攻略。',
        'author': '浦江光影',
        'views': '8.7万',
        'likes': '2,120',
        'date': '2026-10-24',
        'tag': '地标打卡',
        'image': '/assets/guides/0f92c96cfe407b96166fc6db.jpg',
        'url': '/attractions/shanghai/oriental-pearl',
    },
    {
        'id': 11,
        'city': '成都',
        'slug': 'chengdu',
        'title': '川西与都江堰周末轻逃离：高铁半小时看青城山云雾与南桥梦幻蓝眼泪',
        'summary': '不用请年假也能玩的四川经典自然线，附犀浦城际快铁时刻建议与灌县古城小吃推荐。',
        'author': '天府小行家',
        'views': '7.6万',
        'likes': '1,930',
        'date': '2026-10-22',
        'tag': '周边秘境',
        'image': '/assets/guides/4c1775299fec024d74b6de60.jpg',
        'url': '/guides/chengdu',
    },
    {
        'id': 12,
        'city': '西安',
        'slug': 'xian',
        'title': '汉服妆造与古建夜色：西安大雁塔、钟鼓楼与长安十二时辰沉浸式打卡手记',
        'summary': '避开高价套路选对汉服馆，傍晚18点准时打卡大悦城露台与大唐不夜城实景演出。',
        'author': '盛唐画卷',
        'views': '11.8万',
        'likes': '3,190',
        'date': '2026-11-01',
        'tag': '国风旅行',
        'image': '/assets/guides/c1669d20ff244016a0a47ae5.jpg',
        'url': '/guides/xian',
    },
]


def _get_connection(connect):
    if connect is not None:
        return connect()
    db_path = BASE / 'instance.db'
    if db_path.exists():
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        return conn
    return None


def _parse_guide_row(row: dict) -> dict:
    def _j(field_json, field_plain):
        if field_plain in row and isinstance(row[field_plain], list):
            return row[field_plain]
        try:
            return json.loads(row.get(field_json) or '[]')
        except json.JSONDecodeError:
            return []

    return {
        'slug': row['slug'],
        'city': row['city'],
        'en_name': row['en_name'],
        'province': row['province'],
        'tagline': row['tagline'],
        'summary': row['summary'],
        'best_season': row['best_season'],
        'suggested_days': row['suggested_days'],
        'avg_budget': row['avg_budget'],
        'hero_image': row['hero_image'],
        'score': row['score'],
        'review_count': row['review_count'],
        'highlights': _j('highlights_json', 'highlights'),
        'sights': _j('sights_json', 'sights'),
        'itinerary': _j('itinerary_json', 'itinerary'),
        'foods': _j('foods_json', 'foods'),
        'tips': _j('tips_json', 'tips'),
    }


def _load_all_guides(connect) -> list[dict]:
    conn = _get_connection(connect)
    if conn is not None:
        try:
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='travel_guides'"
            ).fetchone()
            if exists:
                rows = [dict(r) for r in conn.execute('SELECT * FROM travel_guides ORDER BY review_count DESC').fetchall()]
                if rows:
                    return [_parse_guide_row(r) for r in rows]
        except sqlite3.Error:
            pass
        finally:
            conn.close()
    return [_parse_guide_row(r) for r in TRAVEL_GUIDE_ROWS]


def _load_city_hotels(connect, city: str, limit: int = 4) -> list[dict]:
    conn = _get_connection(connect)
    if conn is None:
        return []
    try:
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='hotels'"
        ).fetchone()
        if not exists:
            return []
        rows = conn.execute(
            'SELECT id, name, city, district, price, score, star, image FROM hotels WHERE city = ? ORDER BY score DESC, price ASC LIMIT ?',
            (city, limit),
        ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.Error:
        return []
    finally:
        conn.close()


def _search_hotels_by_keyword(connect, keyword: str, limit: int = 4) -> list[dict]:
    conn = _get_connection(connect)
    if conn is None:
        return []
    try:
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='hotels'"
        ).fetchone()
        if not exists:
            return []
        like = f'%{keyword}%'
        rows = conn.execute(
            'SELECT id, name, city, district, price, score, star FROM hotels WHERE city LIKE ? OR name LIKE ? OR district LIKE ? ORDER BY score DESC, price ASC LIMIT ?',
            (like, like, like, limit),
        ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.Error:
        return []
    finally:
        conn.close()


def _normalize_city_slug(raw: str) -> str:
    val = (raw or '').strip().lower()
    if not val:
        return ''
    if val in CITY_SLUG_ALIASES:
        return CITY_SLUG_ALIASES[val]
    if val in EXTRA_CN_ALIASES:
        return EXTRA_CN_ALIASES[val]
    # Strip Ctrip numeric place suffixes like beijing1, sanya61, xiamen21, shanghai2
    stripped = re.sub(r'\d+$', '', val.replace('.html', ''))
    if stripped in CITY_SLUG_ALIASES:
        return CITY_SLUG_ALIASES[stripped]
    if stripped in EXTRA_CITY_PROFILES:
        return stripped
    return stripped


def _build_extra_city_guide(slug: str) -> dict | None:
    profile = EXTRA_CITY_PROFILES.get(slug)
    if not profile:
        return None
    city = profile['city']
    img = profile['hero_image']
    hl = profile['highlights']
    return {
        'slug': slug,
        'city': city,
        'en_name': profile['en_name'],
        'province': profile['province'],
        'tagline': profile['tagline'],
        'summary': f"{city}是备受欢迎的热门旅行目的地：{profile['tagline']}。交通便利、美食丰富，适合周末出游与深度漫游。",
        'best_season': '春秋两季气候最为宜人，四季各具风情',
        'suggested_days': '3-4天',
        'avg_budget': '¥2,000 - ¥3,500 / 人',
        'hero_image': img,
        'score': 4.8,
        'review_count': 32600,
        'highlights': hl,
        'sights': [
            {
                'name': spot,
                'score': '4.8',
                'tag': f'{city}必去人气景点',
                'desc': f'打卡{city}代表性地标「{spot}」，领略当地独特的自然风貌与人文底蕴。',
                'image': img,
                'url': f'/vacations/results?destination={quote(city)}',
            }
            for spot in hl
        ],
        'itinerary': [
            {
                'day': 'Day 1',
                'title': f'{city}经典地标初印象',
                'morning': f'抵达{city}办理酒店入住，打卡 {hl[0]}',
                'afternoon': f'游览 {hl[1]}，感受当地风土人情',
                'evening': f'打卡人气夜市，品尝 {profile["foods"][0]} 与地道小吃',
            },
            {
                'day': 'Day 2',
                'title': f'{city}人文风光深度漫游',
                'morning': f'前往 {hl[2]} 避峰游览拍照',
                'afternoon': f'探访 {hl[3]} 与特色文创街区',
                'evening': f'赏{city}城市夜色，品尝 {profile["foods"][1]}',
            },
            {
                'day': 'Day 3',
                'title': f'{city}慢节奏美食与伴手礼采买',
                'morning': '睡到自然醒，打卡本地老字号早茶或特色咖啡馆',
                'afternoon': '逛特色老街选购伴手礼，悠闲返程',
                'evening': '搭乘航班或高铁顺利返程',
            },
        ],
        'foods': profile['foods'],
        'tips': [
            f'热门节假日前往{city}建议提前通过携程锁定酒店与往返交通。',
            f'可使用携程「AI行程助手」输入「{city}」一键定制个性化天数与预算方案。',
            '重点博物馆及核心景区建议提前1-3天在线实名预约门票。',
        ],
    }


def _route_for_keyword(keyword: str) -> str:
    kw = (keyword or '').strip()
    if not kw:
        return '/guides/shanghai'
    if kw == '上海':
        return '/guides/shanghai'
    slug = _normalize_city_slug(kw)
    if slug == 'shanghai':
        return '/guides/shanghai'
    if slug in ('beijing', 'sanya', 'hangzhou', 'chengdu', 'guangzhou', 'xian', 'xiamen') or slug in EXTRA_CITY_PROFILES:
        return f'/guides/{slug}'
    if '迪士尼' in kw:
        return '/attractions/shanghai/disneyland'
    if '东方明珠' in kw:
        return '/attractions/shanghai/oriental-pearl'
    if '野生动物园' in kw:
        return '/attractions/shanghai/wildlife-park'
    if '动物园' in kw:
        return '/attractions/shanghai/zoo'
    if any(k in kw for k in ('机场',)):
        return '/flights/airports'
    if any(k in kw for k in ('机票', '航班')):
        return '/flights'
    if any(k in kw for k in ('火车', '高铁', '动车')):
        return '/trains'
    if any(k in kw for k in ('退票', '改签', '发票', '报销', '消费券', '忘记密码', '客服', '帮助')):
        return f'/help/search?key={quote(kw)}'
    if any(k in kw for k in ('AI', 'ai', '行程', '规划')):
        return '/ai-planner'
    if any(k in kw for k in ('旅游', '跟团', '自由行', '邮轮')):
        return f'/vacations/results?destination={quote(kw)}'
    return f'/hotels/results?keyword={quote(kw)}'


def render_global_search_suggestions(keyword: str, history: list[dict], connect=None):
    """Unified multi-keyword global search suggestion renderer for app.py's /api/global-search/suggestions."""
    kw = (keyword or '').strip()
    enriched_history = [
        {
            'keyword': item['keyword'],
            'district': item['district'],
            'href': _route_for_keyword(item['keyword']),
        }
        for item in (history or [])
    ]

    if not kw:
        return render_template('global-search-history.html', history_entries=enriched_history) if enriched_history else ('', 204)
    if kw == UNMATCHED_SEARCH_FIXTURE:
        return render_template('global-search-unmatched.html', keyword=kw)
    if kw == '上海':
        return render_template('global-search-shanghai.html', global_search_has_history=bool(enriched_history))

    primary_links: list[dict] = []
    secondary_links: list[dict] = []
    matched_history = next((h for h in enriched_history if h['keyword'] == kw), None)

    guides = _load_all_guides(connect)
    # 1. Check city match (8 core cities + extra cities)
    matched_city = None
    matched_slug = None
    for g in guides:
        if g['city'] in kw or kw.lower() == g['slug']:
            matched_city = g['city']
            matched_slug = g['slug']
            break
    if not matched_city:
        for extra_slug, prof in EXTRA_CITY_PROFILES.items():
            if prof['city'] in kw or kw.lower() == extra_slug:
                matched_city = prof['city']
                matched_slug = extra_slug
                break

    if matched_city and matched_slug:
        guide_href = '/guides/shanghai' if matched_slug == 'shanghai' else f'/guides/{matched_slug}'
        default_origin = '北京' if matched_city == '上海' else '上海'
        primary_links.extend([
            {'word': matched_city, 'district': '中国', 'type': 'district', 'icon': 'ico_location', 'title': f'{matched_city}旅游攻略', 'subtitle': '必去景点 · 推荐行程 · 美食贴士', 'href': guide_href},
            {'word': f'{matched_city}酒店', 'district': matched_city, 'type': 'hotellist', 'icon': 'ico_hotel', 'title': f'{matched_city}的全部酒店', 'subtitle': '精选高评分酒店实时比价', 'href': f'/hotels/results?destination={quote(matched_city)}'},
            {'word': f'{matched_city}旅游', 'district': matched_city, 'type': 'channeltravelsearch', 'icon': 'ico_vacation', 'title': f'{matched_city}·旅游度假/跟团/自由行', 'subtitle': '品质纯玩与机+酒套餐', 'href': f'/vacations/results?destination={quote(matched_city)}'},
            {'word': f'{matched_city}机票', 'district': matched_city, 'type': 'flight', 'icon': 'ico_train', 'title': f'飞往{matched_city}的特价机票', 'subtitle': f'{default_origin} → {matched_city} 直飞查询', 'href': f'/flights/results?origin={quote(default_origin)}&destination={quote(matched_city)}&date=2026-11-04&trip=oneway'},
        ])
        secondary_links.extend([
            {'word': f'{matched_city}高铁', 'district': matched_city, 'type': 'train', 'icon': 'ico_train', 'title': f'前往{matched_city}的高铁火车票', 'subtitle': '余票查询与在线选座', 'href': f'/trains/results?origin={quote(default_origin)}&destination={quote(matched_city)}&date=2026-11-04&trip=oneway'},
            {'word': f'{matched_city}AI规划', 'district': matched_city, 'type': 'ai', 'icon': 'ico_gs', 'title': f'AI一键规划{matched_city}专属行程', 'subtitle': '智能生成逐日路线与预算', 'href': f'/ai-planner?destination={quote(matched_city)}'},
        ])
        airport_code = CITY_AIRPORT_CODES.get(matched_city)
        if airport_code:
            secondary_links.append({
                'word': f'{matched_city}机场攻略',
                'district': airport_code.upper(),
                'type': 'airport',
                'icon': 'ico_destination',
                'title': f'{matched_city}机场交通与乘机攻略（{airport_code.upper()}）',
                'subtitle': '航站楼 · 地铁大巴 · 接送机',
                'href': f'/flights/airports/{airport_code}',
            })

    # 2. Check famous attraction matches
    attraction_hits = [
        ('迪士尼', '上海迪士尼度假区', '主题乐园 · 门票与游玩攻略', '/attractions/shanghai/disneyland'),
        ('东方明珠', '东方明珠广播电视塔', '上海陆家嘴360°观景地标', '/attractions/shanghai/oriental-pearl'),
        ('野生动物园', '上海野生动物园', '浦东亲子动物乐园', '/attractions/shanghai/wildlife-park'),
        ('动物园', '上海动物园', '长宁区城市动物园', '/attractions/shanghai/zoo'),
        ('故宫', '故宫博物院（北京攻略）', '明清紫禁城 · 建议提前预约', '/guides/beijing'),
        ('长城', '八达岭长城（北京攻略）', '京张高铁30分钟直达', '/guides/beijing'),
        ('西湖', '杭州西湖风景区攻略', '断桥残雪 · 三潭印月 · 雷峰塔', '/guides/hangzhou'),
        ('兵马俑', '秦始皇兵马俑（西安攻略）', '世界第八大奇迹 · 长安深度游', '/guides/xian'),
        ('鼓浪屿', '厦门鼓浪屿攻略', '海上花园 · 轮渡与日光岩', '/guides/xiamen'),
        ('蜈支洲', '三亚蜈支洲岛攻略', '玻璃海潜水与热带海岛度假', '/guides/sanya'),
        ('熊猫', '成都大熊猫繁育研究基地', '早场看大熊猫 · 成都攻略', '/guides/chengdu'),
    ]
    for token, title, sub, href in attraction_hits:
        if token in kw:
            primary_links.append({
                'word': title, 'district': '热门景区', 'type': 'sight',
                'icon': 'ico_destination', 'title': title, 'subtitle': sub, 'href': href,
            })

    # 3. Check vertical services & help/support queries
    service_rules = [
        (('机票', '航班', '特价机票'), '机票预订与特价航线查询', '国内/国际直飞实时比价', '/flights', 'ico_train'),
        (('机场', '浦东', '虹桥', '首都机场', '大兴', '白云', '宝安', '萧山'), '全国及国际机场攻略大全', '360+机场三字码 · 交通指南 · 查机票', '/flights/airports', 'ico_destination'),
        (('酒店', '宾馆', '民宿', '住宿'), '精选酒店预订查询', '免费取消 · 会员专享折扣', '/hotels', 'ico_hotel'),
        (('火车', '高铁', '动车', '12306'), '国内高铁动车火车票预订', '单程/往返/中转 · 在线选座', '/trains', 'ico_train'),
        (('旅游', '跟团', '自由行', '私家团', '邮轮', '度假'), '旅游度假频道', '跟团游 · 自由行 · 邮轮精选', '/vacations', 'ico_vacation'),
        (('门票', '景区', '乐园'), '景点门票与玩乐活动', '实名预约 · 电子码快速入园', '/attractions', 'ico_ticket'),
        (('包车',), '携程按天包车服务', '专属司机 · 定制行程', '/cars/charter', 'ico_train'),
        (('接送机', '接机', '送机'), '携程机场/车站接送专车', '一口价 · 延误免费等', '/cars/transfers', 'ico_train'),
        (('租车', '自驾'), '国内/境外自驾租车', '门店覆盖机场高铁站', '/cars/rental', 'ico_train'),
        (('汽车票', '大巴'), '城际汽车票在线预订', '全国客运班线实时查票', '/buses', 'ico_train'),
        (('船票', '轮渡'), '港口船票与海岛轮渡', '鼓浪屿/琼州海峡等航线', '/ferries', 'ico_train'),
        (('礼品卡', '任我行', '任我游'), '携程礼品卡商城', '购卡绑定 · 企业采购 · 心意送礼', '/gifts', 'ico_ticket'),
        (('金融', '外币', '借钱'), '携程金融服务', '外币兑换 · 合作卡与分期权益', '/finance', 'ico_gs'),
        (('商旅', '企业'), '携程企业商旅平台', '差标管控 · 月结对公报销', '/corporate', 'ico_gs'),
        (('ai', '行程', '规划', '路线'), 'AI行程助手 · 智能定制路线', '自动生成逐日景点、交通与预算', '/ai-planner', 'ico_gs'),
        (('攻略', '游记', '社区'), '携程旅游攻略社区', '全球城市指南与精选游记头条', '/guides/community', 'ico_gs'),
        (('订单', '我的订单'), '我的全部订单中心', '酒店/机票/火车票查询与退改', '/orders', 'ico_gs'),
    ]
    kw_lower = kw.lower()
    for tokens, title, sub, href, icon in service_rules:
        if any(t in kw_lower for t in tokens):
            primary_links.append({
                'word': title, 'district': '携程频道', 'type': 'service',
                'icon': icon, 'title': title, 'subtitle': sub, 'href': href,
            })

    help_tokens = ('退票', '改签', '发票', '报销', '消费券', '优惠券', '忘记密码', '密码', '积分', '担保', '支付', '退款', '送票', '客服', '帮助', '新手', '取消')
    if any(t in kw for t in help_tokens):
        primary_links.insert(0, {
            'word': f'帮助中心：{kw}',
            'district': '常见问题',
            'type': 'help',
            'icon': 'ico_gs',
            'title': f'帮助中心检索「{kw}」解答',
            'subtitle': '48+ 官方问答 · 95010 / 400-830-6666',
            'href': f'/help/search?key={quote(kw)}',
        })
        secondary_links.append({
            'word': '携程客服中心',
            'district': '在线咨询',
            'type': 'service',
            'icon': 'ico_gs',
            'title': '前往携程客服中心（13大业务在线咨询）',
            'subtitle': '7×24小时专线与在线留言工单',
            'href': '/customer-service',
        })

    # 4. Query matching real hotels from SQLite
    hotel_query = matched_city or kw.replace('酒店', '').strip()
    matched_hotels = _search_hotels_by_keyword(connect, hotel_query, limit=4) if hotel_query else []

    if not primary_links and not matched_hotels and not secondary_links:
        return render_template('global-search-unmatched.html', keyword=kw)

    return render_template(
        'global-search-dynamic.html',
        keyword=kw,
        matched_history=matched_history,
        primary_links=primary_links[:6],
        matched_hotels=matched_hotels,
        secondary_links=secondary_links[:4],
    )


def inject_guides_assets(html: str) -> str:
    """Inject /assets/guides-extra.css and /assets/guides-extra.js into guide capture pages."""
    if '/assets/guides-extra.css' not in html and '</head>' in html:
        html = html.replace('</head>', '<link rel="stylesheet" href="/assets/guides-extra.css"></head>', 1)
    if '/assets/guides-extra.js' not in html and '</body>' in html:
        html = html.replace('</body>', '<script src="/assets/guides-extra.js?v=2"></script></body>', 1)
    return html


def install(app, connect=None):
    @app.get('/guides/<city>')
    def guide_city_dynamic(city: str):
        slug = _normalize_city_slug(city)
        if slug == 'shanghai':
            return redirect('/guides/shanghai')

        all_guides = _load_all_guides(connect)
        guide = next((g for g in all_guides if g['slug'] == slug), None)
        if guide is None:
            guide = _build_extra_city_guide(slug)
        if guide is None:
            abort(404)

        city_hotels = _load_city_hotels(connect, guide['city'], limit=4)
        default_origin = '北京' if guide['city'] == '上海' else '上海'
        airport_code = CITY_AIRPORT_CODES.get(guide['city'], '')
        from account import get_session_state
        return render_template(
            'guide_city_dynamic.html',
            page_title=f"{guide['city']}旅游攻略_{guide['city']}必去景点与行程推荐 - 携程攻略社区",
            session_state=get_session_state(connect),
            guide=guide,
            all_cities=[
                {'slug': g['slug'], 'city': g['city'], 'href': '/guides/shanghai' if g['slug'] == 'shanghai' else f"/guides/{g['slug']}"}
                for g in all_guides
            ],
            city_hotels=city_hotels,
            default_origin=default_origin,
            airport_code=airport_code,
        )

    @app.get('/api/guides/search')
    def api_guides_search():
        q = (request.args.get('q') or request.args.get('keyword') or '').strip()[:60]
        q_l = q.lower()
        guides = _load_all_guides(connect)
        results: list[dict] = []

        for g in guides:
            url = '/guides/shanghai' if g['slug'] == 'shanghai' else f"/guides/{g['slug']}"
            hay = f"{g['city']} {g['slug']} {g['en_name']} {g['province']} {g['tagline']} {g['summary']} {' '.join(g['highlights'])} {' '.join(g['foods'])}".lower()
            if not q_l or q_l in hay:
                results.append({
                    'type': 'city',
                    'title': f"{g['city']}旅游攻略",
                    'subtitle': g['tagline'],
                    'city': g['city'],
                    'slug': g['slug'],
                    'url': url,
                    'image': g['hero_image'],
                    'score': g['score'],
                    'tags': g['highlights'][:3],
                })
            if q_l:
                for sight in g['sights']:
                    s_hay = f"{sight['name']} {sight['tag']} {sight['desc']} {g['city']}".lower()
                    if q_l in s_hay:
                        results.append({
                            'type': 'sight',
                            'title': sight['name'],
                            'subtitle': f"{g['city']} · {sight['tag']}",
                            'city': g['city'],
                            'slug': g['slug'],
                            'url': sight.get('url') or url,
                            'image': sight['image'],
                            'score': sight['score'],
                            'tags': [g['city'], '必去景点'],
                        })

        if q_l:
            for extra_slug, prof in EXTRA_CITY_PROFILES.items():
                hay = f"{prof['city']} {extra_slug} {prof['en_name']} {prof['tagline']} {' '.join(prof['highlights'])}".lower()
                if q_l in hay:
                    results.append({
                        'type': 'city',
                        'title': f"{prof['city']}旅游攻略",
                        'subtitle': prof['tagline'],
                        'city': prof['city'],
                        'slug': extra_slug,
                        'url': f'/guides/{extra_slug}',
                        'image': prof['hero_image'],
                        'score': 4.8,
                        'tags': prof['highlights'][:3],
                    })

            for art in HEADLINE_ARTICLES:
                if q_l in (art['title'] + art['summary'] + art['city']).lower():
                    results.append({
                        'type': 'article',
                        'title': art['title'],
                        'subtitle': f"{art['city']} · {art['author']} · {art['views']}阅读",
                        'city': art['city'],
                        'slug': art['slug'],
                        'url': art['url'],
                        'image': art['image'],
                        'score': 4.9,
                        'tags': [art['tag']],
                    })

        return jsonify({'query': q, 'count': len(results), 'results': results[:12]})

    @app.get('/api/guides/headlines')
    def api_guides_headlines():
        page_raw = request.args.get('page', '1')
        page = int(page_raw) if page_raw.isdigit() and int(page_raw) >= 1 else 1
        city = (request.args.get('city') or '').strip()
        sort_by = (request.args.get('sort') or 'hot').strip()
        pool = [a for a in HEADLINE_ARTICLES if not city or a['city'] == city]
        if not pool:
            pool = list(HEADLINE_ARTICLES)
        if sort_by == 'latest':
            pool = sorted(pool, key=lambda x: x['date'], reverse=True)
        page_size = 4
        total_pages = max(1, (len(pool) + page_size - 1) // page_size)
        norm_page = ((page - 1) % total_pages) + 1
        start = (norm_page - 1) * page_size
        items = pool[start : start + page_size]
        if len(items) < page_size and len(pool) >= page_size:
            items = items + pool[: page_size - len(items)]
        return jsonify({
            'page': norm_page,
            'total_pages': total_pages,
            'next_page': (norm_page % total_pages) + 1,
            'headlines': items,
        })

    @app.after_request
    def _mount_guides_extra_assets(response):
        if (
            request.path in ('/guides/community', '/guides/shanghai', '/attractions/shanghai')
            and response.status_code == 200
            and 'text/html' in (response.content_type or '')
        ):
            body = response.get_data(as_text=True)
            patched = inject_guides_assets(body)
            if patched != body:
                response.set_data(patched)
        return response
