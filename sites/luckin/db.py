"""SQLite persistence and deterministic seed management for Luckin Coffee Mobile-Only Replica."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
from pathlib import Path
from typing import Any

SITE_DIR = Path(__file__).resolve().parent
SEED_DIR = SITE_DIR / "instance_seed"
SEED_DB = SEED_DIR / "seed.db"
INSTANCE_DIR = Path(os.environ.get("DSW_SITE_INSTANCE", SITE_DIR / "instance"))
APP_DB = INSTANCE_DIR / "app.db"


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS user_profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    nickname TEXT NOT NULL,
    level_label TEXT NOT NULL,
    coffee_beans INTEGER NOT NULL DEFAULT 18,
    balance_cents INTEGER NOT NULL DEFAULT 12000,
    vip_active INTEGER NOT NULL DEFAULT 0,
    vip_plan TEXT NOT NULL DEFAULT '',
    delivery_mode TEXT NOT NULL DEFAULT 'pickup',
    selected_store_id INTEGER NOT NULL DEFAULT 1,
    active_coupon_id INTEGER
);

CREATE TABLE IF NOT EXISTS stores (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    distance_m INTEGER NOT NULL,
    address TEXT NOT NULL,
    hours TEXT NOT NULL,
    store_type TEXT NOT NULL,
    tags_json TEXT NOT NULL DEFAULT '[]',
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    map_x REAL NOT NULL,
    map_y REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    subtitle TEXT NOT NULL DEFAULT '',
    badge TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    category_slug TEXT NOT NULL,
    name TEXT NOT NULL,
    promo_price REAL NOT NULL,
    original_price REAL NOT NULL,
    price_label TEXT NOT NULL DEFAULT '首杯价',
    tags_json TEXT NOT NULL DEFAULT '[]',
    desc TEXT NOT NULL DEFAULT '',
    image_url TEXT NOT NULL,
    hero_url TEXT NOT NULL,
    badge TEXT NOT NULL DEFAULT '',
    is_retail INTEGER NOT NULL DEFAULT 0,
    retail_cat TEXT NOT NULL DEFAULT '',
    sales_label TEXT NOT NULL DEFAULT '',
    is_favorited INTEGER NOT NULL DEFAULT 0,
    sku_groups_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS cart_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    product_slug TEXT NOT NULL,
    product_name TEXT NOT NULL,
    image_url TEXT NOT NULL,
    specs_key TEXT NOT NULL,
    specs_summary TEXT NOT NULL,
    specs_json TEXT NOT NULL DEFAULT '{}',
    unit_price REAL NOT NULL,
    original_unit_price REAL NOT NULL,
    qty INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS coupons (
    id INTEGER PRIMARY KEY,
    tab TEXT NOT NULL DEFAULT 'drink',
    title TEXT NOT NULL,
    tag TEXT NOT NULL DEFAULT '兑换券',
    badge TEXT NOT NULL DEFAULT '新获得',
    amount_label TEXT NOT NULL DEFAULT '9.9',
    unit_label TEXT NOT NULL DEFAULT '元',
    discount_value REAL NOT NULL DEFAULT 5.0,
    fixed_price REAL,
    expires_at TEXT NOT NULL,
    store_note TEXT NOT NULL DEFAULT '附近「上海金茂大厦3F店」等门店可用',
    status TEXT NOT NULL DEFAULT 'available',
    locked INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no TEXT NOT NULL UNIQUE,
    pickup_code TEXT NOT NULL,
    order_type TEXT NOT NULL DEFAULT 'store',
    delivery_mode TEXT NOT NULL DEFAULT 'pickup',
    store_name TEXT NOT NULL,
    items_json TEXT NOT NULL,
    subtotal REAL NOT NULL,
    discount REAL NOT NULL DEFAULT 0,
    total_paid REAL NOT NULL,
    payment_method TEXT NOT NULL DEFAULT '瑞幸余额',
    status TEXT NOT NULL DEFAULT 'preparing',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

STANDARD_COFFEE_SKU = [
    {
        "name": "杯型",
        "options": [
            {"label": "大杯", "sub": "约450ml", "delta": 0, "default": True, "ribbon": ""},
            {"label": "超大杯+¥3", "sub": "约596ml", "delta": 3, "default": False, "ribbon": "限量联名杯·用完即止"},
        ],
    },
    {
        "name": "温度",
        "options": [
            {"label": "冰", "sub": "", "delta": 0, "default": True, "ribbon": ""},
            {"label": "热", "sub": "", "delta": 0, "default": False, "ribbon": ""},
        ],
    },
    {
        "name": "咖啡豆",
        "options": [
            {"label": "意式拼配", "sub": "坚果基调 香醇口感", "delta": 0, "default": True, "ribbon": "IIAC金奖"},
            {"label": "深烘拼配", "sub": "黑巧尾韵 浓郁口感", "delta": 0, "default": False, "ribbon": "咖啡更浓"},
            {"label": "云南深烘", "sub": "焦糖榛果 醇厚口感", "delta": 0, "default": False, "ribbon": "云南季限定"},
        ],
    },
    {
        "name": "咖啡浓度",
        "options": [
            {"label": "默认浓度", "sub": "", "delta": 0, "default": True, "ribbon": ""},
            {"label": "加单份浓缩+¥3", "sub": "", "delta": 3, "default": False, "ribbon": ""},
        ],
    },
    {
        "name": "糖度",
        "options": [
            {"label": "标准甜", "sub": "", "delta": 0, "default": False, "ribbon": ""},
            {"label": "少甜", "sub": "", "delta": 0, "default": False, "ribbon": ""},
            {"label": "少少甜", "sub": "", "delta": 0, "default": False, "ribbon": ""},
            {"label": "微甜", "sub": "", "delta": 0, "default": False, "ribbon": ""},
            {"label": "不另外加糖", "sub": "", "delta": 0, "default": True, "ribbon": "推荐"},
        ],
    },
]

WUYANG_HOT_SKU = [
    {
        "name": "杯型",
        "options": [
            {"label": "大杯", "sub": "约450ml", "delta": 0, "default": True, "ribbon": ""},
            {"label": "特大杯+¥3", "sub": "约553ml", "delta": 3, "default": False, "ribbon": "限量联名杯·用完即止"},
        ],
    },
    {
        "name": "温度",
        "options": [
            {"label": "冰", "sub": "", "delta": 0, "default": False, "ribbon": ""},
            {"label": "热", "sub": "", "delta": 0, "default": True, "ribbon": ""},
        ],
    },
    {
        "name": "咖啡豆",
        "options": [
            {"label": "意式拼配", "sub": "坚果基调 香醇口感", "delta": 0, "default": False, "ribbon": "IIAC金奖"},
            {"label": "深烘拼配", "sub": "黑巧尾韵 浓郁口感", "delta": 0, "default": True, "ribbon": "咖啡更浓"},
            {"label": "云南深烘", "sub": "焦糖榛果 醇厚口感", "delta": 0, "default": False, "ribbon": "云南季限定"},
        ],
    },
    {
        "name": "咖啡浓度",
        "options": [
            {"label": "默认浓度", "sub": "", "delta": 0, "default": True, "ribbon": ""},
            {"label": "加单份浓缩+¥3", "sub": "", "delta": 3, "default": False, "ribbon": ""},
        ],
    },
    {
        "name": "糖度",
        "options": [
            {"label": "标准甜", "sub": "", "delta": 0, "default": False, "ribbon": ""},
            {"label": "少甜", "sub": "", "delta": 0, "default": False, "ribbon": ""},
            {"label": "少少甜", "sub": "", "delta": 0, "default": False, "ribbon": ""},
            {"label": "微甜", "sub": "", "delta": 0, "default": True, "ribbon": ""},
            {"label": "不另外加糖", "sub": "", "delta": 0, "default": False, "ribbon": ""},
        ],
    },
]

TEA_SKU = [
    {
        "name": "杯型",
        "options": [
            {"label": "大杯", "sub": "约480ml", "delta": 0, "default": True, "ribbon": ""},
            {"label": "超大杯+¥3", "sub": "约620ml", "delta": 3, "default": False, "ribbon": ""},
        ],
    },
    {
        "name": "温度",
        "options": [
            {"label": "冰", "sub": "", "delta": 0, "default": True, "ribbon": ""},
            {"label": "去冰", "sub": "", "delta": 0, "default": False, "ribbon": ""},
            {"label": "热", "sub": "", "delta": 0, "default": False, "ribbon": ""},
        ],
    },
    {
        "name": "糖度",
        "options": [
            {"label": "标准甜", "sub": "", "delta": 0, "default": False, "ribbon": ""},
            {"label": "半糖", "sub": "", "delta": 0, "default": True, "ribbon": "推荐"},
            {"label": "微甜", "sub": "", "delta": 0, "default": False, "ribbon": ""},
            {"label": "不另外加糖", "sub": "", "delta": 0, "default": False, "ribbon": ""},
        ],
    },
]


def _seed_database(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)

    conn.execute(
        """
        INSERT INTO user_profile (
            id, nickname, level_label, coffee_beans, balance_cents,
            vip_active, vip_plan, delivery_mode, selected_store_id, active_coupon_id
        ) VALUES (1, '小鹿同学', 'LV1 · 小迷鹿', 18, 12000, 0, '', 'pickup', 1, NULL)
        """
    )

    stores = [
        (1, "No.4246", "上海金茂大厦3F店", 282, "浦东新区世纪大道88号金茂大厦裙楼三层3C-06", "08:00-17:00", "pickup",
         json.dumps(["100%冷链鲜奶", "鲜果每日鲜切"], ensure_ascii=False), 31.2353, 121.5055, 50, 44),
        (2, "No.9240", "金茂大厦B1F店", 283, "浦东新区世纪大道88号金茂大厦负一层B1-01-01-D室", "07:00-19:30", "pickup",
         json.dumps(["100%冷链鲜奶", "鲜果每日鲜切"], ensure_ascii=False), 31.2351, 121.5058, 56, 52),
        (3, "No.5108", "Lab·上海览海国际广场·花园洋房主题店", 505, "浦东新区陆家嘴街道160号览海国际广场一层L101A-1号底商", "07:00-20:00", "relax",
         json.dumps(["Luckin Lab", "100%冷链鲜奶"], ensure_ascii=False), 31.2398, 121.5031, 35, 34),
        (4, "No.3812", "陆家嘴正大广场B2店", 335, "浦东新区陆家嘴西路168号正大广场B2层09室", "07:30-21:30", "relax",
         json.dumps(["100%冷链鲜奶", "支持拼单"], ensure_ascii=False), 31.2371, 121.4992, 26, 60),
        (5, "No.6021", "上海国金中心IFC店", 412, "浦东新区世纪大道8号国金中心LG2-18室", "07:30-21:00", "pickup",
         json.dumps(["100%冷链鲜奶", "快取极速达"], ensure_ascii=False), 31.2362, 121.5019, 68, 36),
    ]
    conn.executemany(
        "INSERT INTO stores VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", stores
    )

    categories = [
        (1, "top", "人气Top", "瑞幸必喝爆款，无限回购", "🔥", 1),
        (2, "collab", "原神联名", "联名限定冬日好礼", "限定首发", 2),
        (3, "seasonal", "当季新品", "秋冬暖心限定系列", "冬至五养", 3),
        (4, "tonton", "9.9吨吨节", "爆款天天 9.9 元起", "", 4),
        (5, "fullice", "全冰去水", "锁住原香不稀释", "", 5),
        (6, "latte", "热卖拿铁", "国民口碑经典拿铁", "", 6),
        (7, "americano", "美式家族", "鲜萃提神 0脂轻负担", "", 7),
        (8, "fruitc", "果C美式", "维C果香碰撞鲜萃咖啡", "", 8),
        (9, "nocoffee", "不喝咖啡", "轻乳茶与果汁特饮", "", 9),
        (10, "master", "大师咖啡", "世界冠军团队，诚意推荐", "🏅", 10),
        (11, "lowcal", "百大卡专区", "轻盈好喝无负担", "", 11),
        (12, "butter", "小黄油系列", "新西兰进口黄油风味", "", 12),
        (13, "coconut", "生椰家族", "生椰原创 累计21亿杯", "", 13),
        (14, "freshmilk", "冷链鲜奶", "100%冷链鲜牛奶", "鲜奶拿铁", 14),
        (15, "milktea", "鲜萃奶茶", "原叶鲜萃 轻盈回甘", "", 15),
        (16, "bakery", "甜品简餐", "咖啡绝配烘焙小食", "甜甜圈", 16),
        (17, "merch", "人气周边", "高颜值随行杯与礼盒", "", 17),
    ]
    conn.executemany("INSERT INTO categories VALUES (?,?,?,?,?,?)", categories)

    products = [
        # 人气Top
        (1, "shengye-latte", "top", "生椰拿铁（原创）", 9.9, 20.0, "首杯价",
         ["全球销量第一", "瑞幸专属生椰岛"], "累计销量超21亿杯 | IIAC金奖",
         "/static/img/drink_shengye.png", "/static/img/sku_hero_shengye.jpg", "", 0, "", "", 0, STANDARD_COFFEE_SKU),
        (2, "wuyang-latte", "top", "冬至五养拿铁", 12.9, 20.0, "一口价",
         ["五黑五养", "谷物香浓", "IIAC 金奖豆"], "融合五种黑色食材，以黑养黑",
         "/static/img/drink_wuyang.png", "/static/img/sku_hero_wuyang.jpg", "回归", 0, "", "", 0, WUYANG_HOT_SKU),
        (3, "yunnan-latte", "top", "云南深烘拿铁", 9.9, 17.0, "首杯价",
         ["云南季限定", "原创双烘焙曲线", "单一原产地"], "口感柔和顺滑，咖啡风味浓郁鲜明",
         "/static/img/drink_yunnan.png", "/static/img/sku_hero_shengye.jpg", "", 0, "", "", 0, STANDARD_COFFEE_SKU),
        (4, "classic-thai-tea", "top", "经典泰奶", 9.9, 18.0, "吨吨节特惠",
         ["喝杯暖暖的", "泰式风味红茶"], "每日限购1件｜限时购",
         "/static/img/drink_tainai.png", "/static/img/sku_hero_wuyang.jpg", "热卖", 0, "", "", 0, TEA_SKU),
        (5, "fresh-milk-latte", "top", "鲜奶拿铁", 9.9, 17.0, "首杯价",
         ["100%冷链鲜牛奶", "鲜活营养"], "香甜鲜奶x鲜萃咖啡，口感柔和顺滑",
         "/static/img/drink_xiannai.png", "/static/img/sku_hero_shengye.jpg", "鲜奶", 0, "", "", 0, STANDARD_COFFEE_SKU),
        (6, "butter-latte", "top", "小黄油拿铁（原创）", 9.9, 21.0, "首杯价",
         ["喝杯暖暖的", "累计卖出4亿杯"], "含新西兰进口黄油，低GI",
         "/static/img/drink_huangyou.png", "/static/img/sku_hero_wuyang.jpg", "鲜奶", 0, "", "", 0, STANDARD_COFFEE_SKU),

        # 原神联名
        (7, "collab-double-sticker", "collab", "【贴纸+可动挂件】双杯·冬日新品", 36.9, 44.0, "预估到手",
         ["08:00-17:00限时供应", "联名周边"], "4款可选｜亚克力材质，关节可动",
         "/static/img/drink_double_cup.png", "/static/img/sku_hero_wuyang.jpg", "联名", 0, "", "", 0, WUYANG_HOT_SKU),
        (8, "collab-double-badge", "collab", "【邀请函+徽章】双杯·冬日新品", 36.9, 44.0, "预估到手",
         ["08:00-17:00限时供应", "限量礼遇"], "炖奶上新｜白瓷工艺徽章",
         "/static/img/drink_double_cup.png", "/static/img/sku_hero_wuyang.jpg", "联名", 0, "", "", 0, WUYANG_HOT_SKU),

        # 当季新品
        (9, "wuyang-latte-new", "seasonal", "冬至五养拿铁（联名杯）", 12.9, 20.0, "一口价",
         ["五黑五养", "当季主打"], "五黑谷物与深烘浓缩交融，暖心回归",
         "/static/img/drink_wuyang.png", "/static/img/sku_hero_wuyang.jpg", "新品", 0, "", "", 0, WUYANG_HOT_SKU),
        (10, "jasmine-milk-latte", "seasonal", "茉莉花香鲜奶拿铁", 9.9, 19.0, "首杯价",
         ["100%冷链鲜奶", "横州茉莉"], "清雅茉莉茶韵融入冷链鲜奶拿铁",
         "/static/img/drink_xiannai.png", "/static/img/sku_hero_shengye.jpg", "NEW", 0, "", "", 0, STANDARD_COFFEE_SKU),

        # 大师咖啡
        (11, "master-yunnan", "master", "云南深烘拿铁（SOE）", 9.9, 17.0, "首杯价",
         ["云南季限定", "原创双烘焙曲线", "单一原产地"], "口感柔和顺滑，咖啡风味浓郁鲜明",
         "/static/img/drink_yunnan.png", "/static/img/sku_hero_shengye.jpg", "", 0, "", "", 0, STANDARD_COFFEE_SKU),
        (12, "deep-roast-latte", "master", "深烘拿铁", 9.9, 17.0, "首杯价",
         ["冷热皆宜", "15min+高温慢烘"], "浓醇奶香黑巧，精妙奶咖配比",
         "/static/img/drink_shenhong.png", "/static/img/sku_hero_shengye.jpg", "鲜奶", 0, "", "", 0, STANDARD_COFFEE_SKU),
        (13, "flat-white", "master", "精萃澳瑞白", 9.9, 19.0, "吨吨节特惠",
         ["可换云南深烘SOE豆", "IIAC金奖"], "每日限购1件｜限时购",
         "/static/img/drink_aoruibai.png", "/static/img/sku_hero_shengye.jpg", "鲜奶", 0, "", "", 0, STANDARD_COFFEE_SKU),
        (14, "vanilla-latte", "master", "香草拿铁", 9.9, 19.0, "首杯价",
         ["冷热皆宜", "可换云南深烘SOE豆"], "经典香草风味，丝滑甘甜",
         "/static/img/drink_xiannai.png", "/static/img/sku_hero_shengye.jpg", "鲜奶", 0, "", "", 0, STANDARD_COFFEE_SKU),

        # 美式家族 & 其他分类
        (15, "standard-americano", "americano", "标准美式", 9.9, 16.0, "首杯价",
         ["0脂轻负担", "IIAC金奖豆"], "经典鲜萃美式，坚果可可平衡余韵",
         "/static/img/drink_meishi.png", "/static/img/sku_hero_shengye.jpg", "热卖", 0, "", "", 0, STANDARD_COFFEE_SKU),
        (16, "orange-c-americano", "fruitc", "橙C美式", 9.9, 19.0, "首杯价",
         ["真实橙汁", "0脂清爽"], "阳光甜橙果香遇上鲜萃意式浓缩",
         "/static/img/drink_meishi.png", "/static/img/sku_hero_shengye.jpg", "爆款", 0, "", "", 0, STANDARD_COFFEE_SKU),
        (17, "coconut-americano", "coconut", "生椰美式", 9.9, 19.0, "首杯价",
         ["生椰原创", "清爽解腻"], "清甜冷榨生椰乳碰撞现磨意式浓缩",
         "/static/img/drink_shengye.png", "/static/img/sku_hero_shengye.jpg", "", 0, "", "", 0, STANDARD_COFFEE_SKU),
        (18, "lightly-jasmine-tea", "milktea", "鲜萃轻轻茉莉", 9.9, 16.0, "一口价",
         ["0植脂末", "原叶鲜萃"], "一杯约100大卡，清新茉莉花香",
         "/static/img/drink_tainai.png", "/static/img/sku_hero_shengye.jpg", "轻负担", 0, "", "", 0, TEA_SKU),
        (19, "butter-latte-series", "butter", "小黄油拿铁（招牌）", 9.9, 21.0, "首杯价",
         ["新西兰黄油", "低GI"], "醇厚黄油焦糖香，丝滑不腻",
         "/static/img/drink_huangyou.png", "/static/img/sku_hero_wuyang.jpg", "热卖", 0, "", "", 0, STANDARD_COFFEE_SKU),
        (20, "fresh-milk-special", "freshmilk", "鲜奶拿铁（100%冷链）", 9.9, 17.0, "首杯价",
         ["GAP一级牧场", "优质生牛乳"], "鲜活营养冷链鲜奶，入口绵密回甘",
         "/static/img/drink_xiannai.png", "/static/img/sku_hero_shengye.jpg", "鲜奶", 0, "", "", 0, STANDARD_COFFEE_SKU),
        (21, "tonton-shengye", "tonton", "生椰拿铁（吨吨杯）", 12.9, 23.0, "吨吨节特惠",
         ["超大杯596ml", "畅饮过瘾"], "超大杯生椰拿铁，一次喝到爽",
         "/static/img/drink_shengye.png", "/static/img/sku_hero_shengye.jpg", "吨吨", 0, "", "", 0, STANDARD_COFFEE_SKU),
        (22, "fullice-americano", "fullice", "全冰去水·冰萃美式", 9.9, 18.0, "首杯价",
         ["冰感持久", "原香不淡"], "慢融冰块锁住双份鲜萃风味",
         "/static/img/drink_meishi.png", "/static/img/sku_hero_shengye.jpg", "", 0, "", "", 0, STANDARD_COFFEE_SKU),
        (23, "latte-classic", "latte", "丝绒拿铁", 9.9, 19.0, "首杯价",
         ["小分子丝绒奶", "绵密如云"], "顺滑醇香，经典拿铁升级体验",
         "/static/img/drink_aoruibai.png", "/static/img/sku_hero_shengye.jpg", "", 0, "", "", 0, STANDARD_COFFEE_SKU),
        (24, "nocoffee-thai", "nocoffee", "经典泰奶（不含咖啡）", 9.9, 18.0, "吨吨节特惠",
         ["泰式红茶", "冷热皆宜"], "浓郁泰式红茶底配顺滑奶香",
         "/static/img/drink_tainai.png", "/static/img/sku_hero_wuyang.jpg", "热卖", 0, "", "", 0, TEA_SKU),
        (25, "lowcal-americano", "lowcal", "百大卡·标准美式", 9.9, 16.0, "首杯价",
         ["约15kcal", "0糖0脂"], "健身控卡首选，纯粹咖啡香气",
         "/static/img/drink_meishi.png", "/static/img/sku_hero_shengye.jpg", "低卡", 0, "", "", 0, STANDARD_COFFEE_SKU),
        (26, "bakery-donut", "bakery", "生椰奶油甜甜圈", 8.9, 13.0, "搭配价",
         ["现烤松软", "配咖啡立减"], "松软面包体配清甜椰香奶油",
         "/static/img/drink_wuyang.png", "/static/img/sku_hero_wuyang.jpg", "甜品", 0, "", "", 0, TEA_SKU[:1]),
        (27, "merch-tumbler", "merch", "瑞幸鹿角保温随行杯 500ml", 69.0, 99.0, "会员专享",
         ["316不锈钢", "6小时保温"], "经典瑞幸蓝配色，防漏硅胶密封圈",
         "/static/img/drink_double_cup.png", "/static/img/sku_hero_wuyang.jpg", "周边", 0, "", "", 0, TEA_SKU[:1]),

        # 即享零售商品 (is_retail = 1)
        (101, "jx-liquid-32", "jixiang", "【热销榜单No.1】32杯意式黑咖浓缩咖啡液", 51.0, 99.0, "新人专享价",
         ["特惠", "0糖0脂"], "热量约8kcal/杯，3秒还原现磨美式/拿铁",
         "/static/img/jx_item1.jpg", "/static/img/jx_banner.jpg", "特惠", 1, "liquid", "已售951700", 0, []),
        (102, "jx-instant-18", "jixiang", "瑞幸即溶咖啡2.3g 加量装太空杯 18杯混合口味", 46.0, 99.0, "新人专享价",
         ["特惠", "FD航天冻干"], "0糖·加浓美式·加浓拿铁，冷热水即溶",
         "/static/img/jx_item2.jpg", "/static/img/jx_banner.jpg", "特惠", 1, "instant", "已售679100", 0, []),
        (103, "jx-drip-20", "jixiang", "手冲挂耳咖啡 20片精选风味装", 39.9, 79.0, "限时特惠",
         ["特惠", "新鲜现烘"], "云南/埃塞/巴西三产地手冲体验",
         "/static/img/jx_cat_drip.png", "/static/img/jx_banner.jpg", "热卖", 1, "drip", "已售218400", 0, []),
        (104, "jx-beans-454", "jixiang", "IIAC金奖 意式拼配咖啡豆 454g", 59.0, 108.0, "大促价",
         ["金奖豆", "坚果黑巧"], "门店同源烘焙曲线，适配家用咖啡机",
         "/static/img/jx_cat_beans.png", "/static/img/jx_banner.jpg", "金奖", 1, "beans", "已售156200", 0, []),
    ]
    conn.executemany(
        """
        INSERT INTO products (
            id, slug, category_slug, name, promo_price, original_price, price_label,
            tags_json, desc, image_url, hero_url, badge, is_retail, retail_cat,
            sales_label, is_favorited, sku_groups_json
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        [
            (
                p[0], p[1], p[2], p[3], p[4], p[5], p[6],
                json.dumps(p[7], ensure_ascii=False), p[8], p[9], p[10], p[11],
                p[12], p[13], p[14], p[15], json.dumps(p[16], ensure_ascii=False),
            )
            for p in products
        ],
    )

    coupons = [
        (1, "drink", "新人专享兑换礼", "兑换券", "新获得", "9.9", "元", 3.0, 9.9, "2027-01-05",
         "附近「上海金茂大厦3F店」等门店可用", "available", 0),
        (2, "drink", "添加幸运官后解锁", "兑换券", "待生效", "9.9", "元", 3.0, 9.9, "2026-12-25",
         "添加「lucky好友」后即可生效", "locked", 1),
        (3, "drink", "9.9元×3张饮品周周领", "直减券", "周周领", "5.0", "元", 5.0, None, "2027-01-12",
         "全场指定大杯拿铁/美式可用", "available", 0),
        (4, "jixiang", "即享商城满49减10券", "即享券", "限量", "10", "元", 10.0, None, "2027-01-15",
         "仅限瑞幸即享自营商品使用", "available", 0),
    ]
    conn.executemany(
        "INSERT INTO coupons VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", coupons
    )
    conn.commit()


def ensure_seed_db() -> Path:
    SEED_DIR.mkdir(parents=True, exist_ok=True)
    if not SEED_DB.exists():
        tmp = SEED_DIR / ".seed_build.db"
        if tmp.exists():
            tmp.unlink()
        conn = sqlite3.connect(tmp)
        try:
            _seed_database(conn)
        finally:
            conn.close()
        os.replace(tmp, SEED_DB)
    return SEED_DB


def reset_db() -> None:
    ensure_seed_db()
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    for p in INSTANCE_DIR.glob("app.db*"):
        try:
            p.unlink()
        except OSError:
            pass
    shutil.copy2(SEED_DB, APP_DB)


def get_db() -> sqlite3.Connection:
    if not APP_DB.exists():
        reset_db()
    conn = sqlite3.connect(APP_DB)
    conn.row_factory = sqlite3.Row
    return conn


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any]:
    return dict(row) if row is not None else {}
