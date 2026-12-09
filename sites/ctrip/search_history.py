import shutil
import sqlite3
from pathlib import Path


BASE = Path(__file__).resolve().parent
SEED = BASE / 'search-seed.db'
DB = BASE / 'search-instance.db'

CITY_DISTRICTS = {
    '上海': '中国', '北京': '中国', '三亚': '中国', '杭州': '中国',
    '成都': '中国', '广州': '中国', '西安': '中国', '厦门': '中国',
    '重庆': '中国', '南京': '中国', '苏州': '中国', '青岛': '中国',
    '长沙': '中国', '昆明': '中国', '丽江': '中国', '大理': '中国',
    '云南': '中国', '深圳': '中国', '武汉': '中国', '天津': '中国',
    '香港': '中国香港', '澳门': '中国澳门', '台北': '中国台湾',
    '日本': '亚洲', '东京': '日本', '大阪': '日本', '京都': '日本',
    '新加坡': '亚洲', '曼谷': '泰国', '巴厘岛': '印度尼西亚',
}


def _infer_district(keyword: str, district: str = '') -> str:
    if district and district.strip():
        return district.strip()[:24]
    kw = keyword.strip()
    for key, val in CITY_DISTRICTS.items():
        if key in kw:
            return val
    if any(k in kw for k in ('机票', '航班', '机场', '火车', '高铁', '酒店', '旅游', '门票', '租车', '包车', '接送机', '退票', '改签', '发票', '客服', '帮助')):
        return '快捷服务'
    return '中国'


def initialize():
    if not SEED.exists():
        with sqlite3.connect(SEED) as connection:
            connection.execute('create table search_history (keyword text primary key, district text not null)')
            connection.execute('insert into search_history values (?, ?)', ('上海', '中国'))
    if not DB.exists():
        reset()


def reset():
    shutil.copyfile(SEED, DB)


def entries():
    with sqlite3.connect(DB) as connection:
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute('select keyword, district from search_history order by rowid desc')]


def remember(keyword: str, district: str = ''):
    clean = (keyword or '').strip()[:60]
    if not clean:
        return entries()
    resolved_district = _infer_district(clean, district)
    with sqlite3.connect(DB) as connection:
        connection.execute('delete from search_history where keyword = ?', (clean,))
        connection.execute('insert into search_history values (?, ?)', (clean, resolved_district))
        # Keep history compact (at most 12 recent entries)
        connection.execute(
            'delete from search_history where rowid not in (select rowid from search_history order by rowid desc limit 12)'
        )
    return entries()


def add_entry(keyword: str, district: str = ''):
    return remember(keyword, district)


def remember_shanghai():
    with sqlite3.connect(DB) as connection:
        connection.execute('insert or replace into search_history values (?, ?)', ('上海', '中国'))


def clear():
    with sqlite3.connect(DB) as connection:
        connection.execute('delete from search_history')
