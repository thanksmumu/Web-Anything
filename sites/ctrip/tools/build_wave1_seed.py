#!/usr/bin/env python3
"""Reproducible Wave 1 SQLite seed builder for sites/ctrip.

Builds seed.db (and syncs instance.db to match byte-identically) from
tools/wave1_seed_data.json using only relative paths.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DATA_FILE = Path(__file__).resolve().with_name('wave1_seed_data.json')
SEED = BASE / 'seed.db'
DB = BASE / 'instance.db'


def build_rooms_for_hotel(hotel: dict) -> list[dict]:
    base_price = int(hotel['price'])
    gallery = hotel.get('gallery') or [hotel['image']]
    img1 = gallery[0]
    img2 = gallery[1] if len(gallery) > 1 else img1
    img3 = gallery[2] if len(gallery) > 2 else img2
    star = int(hotel['star'])
    has_bf = int(hotel.get('breakfast', 1))

    if star >= 5:
        specs = [
            ('豪华城景大床房', '1张2米特大床', '45-50㎡', '28-55层', '全景落地窗', '不含早', 0, 1.0, '首住立减', 5, img1),
            ('豪华城景大床房（含双早）', '1张2米特大床', '45-50㎡', '28-55层', '全景落地窗', '含双份中西自助早', 1, 1.15, '领券立减¥80', 4, img2),
            ('尊贵豪华双床房（含双早）', '2张1.35米单人床', '48-55㎡', '35-62层', '全景落地窗', '含双份中西自助早', 1, 1.24, '含行政茶歇', 3, img3),
            ('行政套房（含双早及酒廊礼遇）', '1张2米特大床+独立客厅', '78-88㎡', '58-72层', '270度全景窗', '含双早+行政酒廊', 1, 1.65, '延迟退房至14点', 2, img1),
        ]
    elif star == 4:
        specs = [
            ('精选舒适大床房', '1张1.8米大床', '26-30㎡', '6-15层', '有窗', '含单早' if has_bf else '不含早', has_bf, 1.0, '会员专享价', 6, img1),
            ('高级双床房（含双早）', '2张1.2米单人床', '28-32㎡', '8-18层', '有窗', '含双份早餐', 1, 1.12, '领券立减¥30', 5, img2),
            ('雅致全景大床房（含双早）', '1张1.8米大床', '32-36㎡', '12-20层', '大落地窗', '含双份早餐', 1, 1.26, '免费升房体验', 3, img3),
            ('亲子家庭套房（含三早）', '1张1.8米大床+1张1.2米床', '42-48㎡', '10-18层', '有窗', '含家庭自助早', 1, 1.48, '赠送儿童礼遇', 2, img2),
        ]
    elif star == 3:
        specs = [
            ('舒享大床房', '1张1.8米大床', '20-24㎡', '3-8层', '有窗', '不含早', 0, 1.0, '今日特惠', 6, img1),
            ('舒享大床房（含双早）', '1张1.8米大床', '22-26㎡', '4-10层', '有窗', '含双份早餐', 1, 1.14, '领券立减¥20', 5, img2),
            ('高级双床房（含双早）', '2张1.2米单人床', '24-28㎡', '4-10层', '有窗', '含双份早餐', 1, 1.22, '商旅推荐', 4, img3),
            ('零压静谧影音大床房', '1张1.8米零压大床', '26-30㎡', '6-12层', '有窗', '含双份早餐', 1, 1.35, '百寸投影', 2, img1),
        ]
    else:
        specs = [
            ('特惠标准大床房', '1张1.5米双人床', '15-18㎡', '2-5层', '部分有窗', '不含早', 0, 1.0, '超值特惠', 6, img1),
            ('温馨大床房（有窗）', '1张1.8米大床', '18-22㎡', '3-6层', '有窗', '含单早' if has_bf else '不含早', has_bf, 1.18, '领券立减¥15', 5, img2),
            ('双人标准间（有窗）', '2张1.2米单人床', '20-24㎡', '3-6层', '有窗', '含双早' if has_bf else '不含早', has_bf, 1.28, '高性价比', 4, img3),
        ]

    rooms = []
    for idx, (rname, bed, area, floor, win, bf_label, bf_flag, mult, promo, stock, rimg) in enumerate(specs, start=1):
        price = max(48, int(round(base_price * mult)))
        original_price = int(round(price * 1.15))
        rooms.append({
            'id': int(hotel['id']) * 10 + idx,
            'hotel_id': int(hotel['id']),
            'name': rname,
            'bed_type': bed,
            'area': area,
            'floor': floor,
            'window_info': win,
            'breakfast': bf_label,
            'has_breakfast': bf_flag,
            'free_cancel': 1,
            'cancel_policy': '入住当天18:00前免费取消，逾期扣除首晚房费',
            'max_guests': 3 if '家庭' in rname else 2,
            'price': price,
            'original_price': original_price,
            'promo_tag': promo,
            'stock': stock,
            'image': rimg,
            'amenities': '免费WiFi,独立卫浴,空调,24小时热水,禁烟客房',
        })
    return rooms


def build() -> None:
    payload = json.loads(DATA_FILE.read_text(encoding='utf-8'))
    if SEED.exists():
        SEED.unlink()

    conn = sqlite3.connect(SEED)
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE orders (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            origin TEXT NOT NULL,
            destination TEXT NOT NULL,
            travel_date TEXT NOT NULL,
            passenger TEXT NOT NULL,
            total REAL NOT NULL,
            status TEXT NOT NULL,
            timeline TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT '2026-11-04 09:00',
            title TEXT NOT NULL DEFAULT '',
            subtitle TEXT NOT NULL DEFAULT '',
            meta_json TEXT NOT NULL DEFAULT '{}',
            deleted INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE booking_details (
            order_id TEXT PRIMARY KEY,
            service TEXT NOT NULL DEFAULT '',
            seat TEXT NOT NULL DEFAULT '',
            phone TEXT NOT NULL DEFAULT '',
            document TEXT NOT NULL DEFAULT '',
            trip TEXT NOT NULL DEFAULT 'oneway',
            return_date TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE hotels (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            city TEXT NOT NULL,
            district TEXT NOT NULL,
            address TEXT NOT NULL,
            star INTEGER NOT NULL,
            star_type TEXT NOT NULL,
            score REAL NOT NULL,
            score_label TEXT NOT NULL,
            review_count INTEGER NOT NULL,
            price INTEGER NOT NULL,
            brand TEXT NOT NULL,
            tags TEXT NOT NULL,
            facilities TEXT NOT NULL,
            breakfast INTEGER NOT NULL,
            free_cancel INTEGER NOT NULL,
            image TEXT NOT NULL,
            gallery_json TEXT NOT NULL,
            description TEXT NOT NULL,
            detail_captured INTEGER NOT NULL,
            badge TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE hotel_rooms (
            id INTEGER PRIMARY KEY,
            hotel_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            bed_type TEXT NOT NULL,
            area TEXT NOT NULL,
            floor TEXT NOT NULL,
            window_info TEXT NOT NULL,
            breakfast TEXT NOT NULL,
            has_breakfast INTEGER NOT NULL,
            free_cancel INTEGER NOT NULL,
            cancel_policy TEXT NOT NULL,
            max_guests INTEGER NOT NULL,
            price INTEGER NOT NULL,
            original_price INTEGER NOT NULL,
            promo_tag TEXT NOT NULL,
            stock INTEGER NOT NULL,
            image TEXT NOT NULL,
            amenities TEXT NOT NULL,
            FOREIGN KEY (hotel_id) REFERENCES hotels(id)
        );

        CREATE TABLE flights (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service TEXT NOT NULL,
            carrier TEXT NOT NULL,
            origin TEXT NOT NULL,
            destination TEXT NOT NULL,
            origin_airport TEXT NOT NULL,
            destination_airport TEXT NOT NULL,
            departure TEXT NOT NULL,
            arrival TEXT NOT NULL,
            duration INTEGER NOT NULL,
            price INTEGER NOT NULL,
            business_price INTEGER NOT NULL,
            available INTEGER NOT NULL,
            direct INTEGER NOT NULL,
            ontime_rate TEXT NOT NULL,
            aircraft TEXT NOT NULL,
            discount_tag TEXT NOT NULL
        );

        CREATE TABLE notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            content TEXT NOT NULL,
            sent_at TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            order_id TEXT NOT NULL DEFAULT '',
            deleted INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE user_profile (
            id INTEGER PRIMARY KEY,
            display_name TEXT NOT NULL,
            nickname TEXT NOT NULL,
            real_name TEXT NOT NULL,
            gender TEXT NOT NULL,
            birthday TEXT NOT NULL,
            phone TEXT NOT NULL,
            email TEXT NOT NULL,
            member_level TEXT NOT NULL,
            points INTEGER NOT NULL,
            wallet_balance REAL NOT NULL,
            coupons_count INTEGER NOT NULL,
            avatar TEXT NOT NULL
        );

        CREATE TABLE frequent_passengers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            id_type TEXT NOT NULL,
            id_number TEXT NOT NULL,
            phone TEXT NOT NULL,
            is_default INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE favorites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_type TEXT NOT NULL,
            item_id TEXT NOT NULL,
            title TEXT NOT NULL,
            city TEXT NOT NULL,
            price INTEGER NOT NULL,
            score REAL NOT NULL,
            image TEXT NOT NULL,
            url TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(item_type, item_id)
        );
        """
    )

    p = payload['user_profile']
    cur.execute(
        'INSERT INTO user_profile VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (
            p['id'], p['display_name'], p['nickname'], p['real_name'], p['gender'],
            p['birthday'], p['phone'], p['email'], p['member_level'], p['points'],
            p['wallet_balance'], p['coupons_count'], p['avatar'],
        ),
    )

    for fp in payload['frequent_passengers']:
        cur.execute(
            'INSERT INTO frequent_passengers (id, name, id_type, id_number, phone, is_default) VALUES (?,?,?,?,?,?)',
            (fp['id'], fp['name'], fp['id_type'], fp['id_number'], fp['phone'], fp['is_default']),
        )

    for fav in payload['favorites']:
        cur.execute(
            'INSERT INTO favorites (id, item_type, item_id, title, city, price, score, image, url, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)',
            (
                fav['id'], fav['item_type'], fav['item_id'], fav['title'], fav['city'],
                fav['price'], fav['score'], fav['image'], fav['url'], fav['created_at'],
            ),
        )

    for note in payload['notifications']:
        cur.execute(
            'INSERT INTO notifications (id, title, category, content, sent_at, is_read, order_id, deleted) VALUES (?,?,?,?,?,?,?,0)',
            (note['id'], note['title'], note['category'], note['content'], note['sent_at'], note['is_read'], note['order_id']),
        )

    for order in payload['orders']:
        meta = order.get('meta', {})
        cur.execute(
            'INSERT INTO orders (id, kind, origin, destination, travel_date, passenger, total, status, timeline, created_at, title, subtitle, meta_json, deleted) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,0)',
            (
                order['id'], order['kind'], order['origin'], order['destination'],
                order['travel_date'], order['passenger'], order['total'], order['status'],
                order['timeline'], order['created_at'], order['title'], order['subtitle'],
                json.dumps(meta, ensure_ascii=False),
            ),
        )
        cur.execute(
            'INSERT INTO booking_details (order_id, service, seat, phone, document, trip, return_date) VALUES (?,?,?,?,?,?,?)',
            (
                order['id'],
                meta.get('service', meta.get('room_name', '')),
                meta.get('seat', f"{meta.get('rooms', 1)}间{meta.get('nights', 1)}晚" if order['kind'] == 'hotel' else ''),
                meta.get('phone', ''),
                meta.get('document', ''),
                meta.get('trip', 'oneway'),
                meta.get('return_date', meta.get('checkout', '')),
            ),
        )

    room_count = 0
    for hotel in payload['hotels']:
        cur.execute(
            'INSERT INTO hotels VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (
                hotel['id'], hotel['name'], hotel['city'], hotel['district'], hotel['address'],
                hotel['star'], hotel['star_type'], hotel['score'], hotel['score_label'],
                hotel['review_count'], hotel['price'], hotel['brand'], hotel['tags'],
                hotel['facilities'], hotel['breakfast'], hotel['free_cancel'], hotel['image'],
                json.dumps(hotel['gallery'], ensure_ascii=False), hotel['description'],
                hotel['detail_captured'], hotel.get('badge', ''),
            ),
        )
        for room in build_rooms_for_hotel(hotel):
            cur.execute(
                'INSERT INTO hotel_rooms VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (
                    room['id'], room['hotel_id'], room['name'], room['bed_type'], room['area'],
                    room['floor'], room['window_info'], room['breakfast'], room['has_breakfast'],
                    room['free_cancel'], room['cancel_policy'], room['max_guests'], room['price'],
                    room['original_price'], room['promo_tag'], room['stock'], room['image'],
                    room['amenities'],
                ),
            )
            room_count += 1

    for fl in payload['flights']:
        cur.execute(
            'INSERT INTO flights (service, carrier, origin, destination, origin_airport, destination_airport, departure, arrival, duration, price, business_price, available, direct, ontime_rate, aircraft, discount_tag) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (
                fl['service'], fl['carrier'], fl['origin'], fl['destination'],
                fl['origin_airport'], fl['destination_airport'], fl['departure'],
                fl['arrival'], fl['duration'], fl['price'], fl['business_price'],
                fl['available'], fl['direct'], fl['ontime_rate'], fl['aircraft'],
                fl['discount_tag'],
            ),
        )

    conn.commit()
    conn.close()

    shutil.copyfile(SEED, DB)
    print(f"Built {SEED.name} and synced {DB.name}: "
          f"{len(payload['hotels'])} hotels, {room_count} rooms, "
          f"{len(payload['flights'])} flights, {len(payload['orders'])} orders, "
          f"{len(payload['notifications'])} notifications.")


if __name__ == '__main__':
    build()
