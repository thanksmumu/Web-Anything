#!/usr/bin/env python3
"""Declarative idempotent SQLite seed fragment for Ctrip Mobile-exclusive channels.

Populates:
  - scenic_tickets: 12 scenic attractions with multi-tier ticket SKUs (门票·玩乐)
  - car_services: 18 car rental / airport transfer / charter options (用车·租车/接送机/包车)
  - bus_ferry_routes: 16 bus, ferry, tourist shuttle, and airport-bus schedules (汽车票/船票)
  - mobile_state: daily sign-in & online flight/train check-in boarding pass state

Safe to run repeatedly via `apply_seed(conn)` without touching Wave 1 / Wave 2 tables.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any


SCENIC_TICKETS: list[dict[str, Any]] = [
    {
        "id": "tk_sh_disney",
        "name": "上海迪士尼度假区",
        "city": "上海",
        "category": "景点门票",
        "level": "5A级热门乐园",
        "rank_badge": "上海必打卡 Top 1",
        "score": 4.8,
        "heat": 9.9,
        "review_count": 268420,
        "address": "浦东新区川沙新镇黄赵路310号",
        "open_hours": "08:30 - 21:30",
        "price": 475,
        "original_price": 539,
        "tags": "可订今日,随时退,携程优选,刷身份证入园",
        "image": "/assets/vacations/a93890ddd46416f85271621c.jpg",
        "summary": "奇幻童话城堡、疯狂动物城主题园区与夜间烟花光影秀一站畅玩。",
        "skus": [
            {"sku_id": "disney_adult_1d", "group": "一日票", "name": "上海迪士尼一日标准票（成人）", "price": 475, "orig": 539, "policy": "随时退 · 刷身份证直接入园", "note": "含全部主题园区项目"},
            {"sku_id": "disney_child_1d", "group": "一日票", "name": "上海迪士尼一日儿童/长者票", "price": 356, "orig": 399, "policy": "随时退 · 身高1.0-1.4米适用", "note": "需与成人票同行入园"},
            {"sku_id": "disney_early_1d", "group": "尊享套票", "name": "一日标准票 + 早享卡（提前1小时入园）", "price": 644, "orig": 708, "policy": "条件退 · 含疯狂动物城优先体验", "note": "人气爆款"},
            {"sku_id": "disney_2d", "group": "两日联票", "name": "上海迪士尼两日联票（成人）", "price": 858, "orig": 968, "policy": "随时退 · 连续2日无限次入园", "note": "深度畅玩推荐"},
        ],
    },
    {
        "id": "tk_sh_pearl",
        "name": "东方明珠广播电视塔",
        "city": "上海",
        "category": "景点门票",
        "level": "5A级地标",
        "rank_badge": "上海必打卡 Top 2",
        "score": 4.7,
        "heat": 9.6,
        "review_count": 142310,
        "address": "浦东新区世纪大道1号",
        "open_hours": "09:00 - 21:00",
        "price": 199,
        "original_price": 220,
        "tags": "可订今日,随时退,携程优选,259米全透明悬空廊",
        "image": "/assets/guides/6f758da52be4a76a858dd781.jpg",
        "summary": "陆家嘴天际线标志建筑，登259米全透明悬空观光廊俯瞰浦江两岸。",
        "skus": [
            {"sku_id": "pearl_2ball", "group": "观光票", "name": "二球联票（263米主观光层+259米悬空廊+陈列馆）", "price": 199, "orig": 220, "policy": "随时退 · 即买即用", "note": "最受欢迎"},
            {"sku_id": "pearl_3ball", "group": "观光票", "name": "三球太空舱联票（含351米太空舱）", "price": 299, "orig": 330, "policy": "随时退 · 刷二维码入园", "note": "360度云端视角"},
            {"sku_id": "pearl_buffet", "group": "餐票套票", "name": "二球观光 + 267米旋转餐厅自助晚餐", "price": 468, "orig": 528, "policy": "提前2小时可退 · 含靠窗景观席", "note": "约会精选"},
        ],
    },
    {
        "id": "tk_sh_wildlife",
        "name": "上海野生动物园",
        "city": "上海",
        "category": "景点门票",
        "level": "5A级景区",
        "rank_badge": "上海必打卡 Top 3",
        "score": 4.7,
        "heat": 9.4,
        "review_count": 131800,
        "address": "浦东新区南六公路178号",
        "open_hours": "09:00 - 17:00",
        "price": 165,
        "original_price": 185,
        "tags": "可订今日,随时退,亲子必玩,含车入区游览",
        "image": "/assets/guides/50790037cf18b767002b75f4.jpg",
        "summary": "国家级野生动物园，步行区与猛兽车入区双重体验，近距离观赏大熊猫与长颈鹿。",
        "skus": [
            {"sku_id": "wild_adult", "group": "门票", "name": "上海野生动物园成人票（含免费大巴车入区）", "price": 165, "orig": 185, "policy": "随时退 · 扫码快速入园", "note": "含动物迎宾表演"},
            {"sku_id": "wild_feed", "group": "投喂套票", "name": "成人票 + 猛兽投喂体验车（VIP通道）", "price": 235, "orig": 265, "policy": "随时退 · 专车近距离互动", "note": "亲子首选"},
        ],
    },
    {
        "id": "tk_sh_cruise",
        "name": "黄浦江游览（十六铺码头夜游）",
        "city": "上海",
        "category": "浦江游览",
        "level": "携程精选夜游",
        "rank_badge": "夜游榜 Top 1",
        "score": 4.8,
        "heat": 9.3,
        "review_count": 89420,
        "address": "黄浦区中山东二路481号十六铺1号码头",
        "open_hours": "11:00 - 21:30",
        "price": 138,
        "original_price": 160,
        "tags": "可订今日,随时退,携程优选,外滩夜景",
        "image": "/assets/guides/cd1373ec159c294d3bcdd35f.jpg",
        "summary": "45分钟精华航线，一次尽览万国建筑博览群与陆家嘴霓虹天际线。",
        "skus": [
            {"sku_id": "cruise_std", "group": "精华游船", "name": "浦江精华游船票（19:00-21:00黄金夜航）", "price": 138, "orig": 160, "policy": "开航前1小时可退 · 电子码登船", "note": "含露天观景甲板"},
            {"sku_id": "cruise_vip", "group": "VIP包厢", "name": "浦江游船二层VIP景观席 + 茶歇", "price": 228, "orig": 268, "policy": "随时退 · 优先登船通道", "note": "全景无遮挡"},
        ],
    },
    {
        "id": "tk_sh_zoo",
        "name": "上海动物园",
        "city": "上海",
        "category": "景点门票",
        "level": "4A级城市公园",
        "rank_badge": "亲子公园榜 Top 2",
        "score": 4.8,
        "heat": 8.8,
        "review_count": 28600,
        "address": "长宁区虹桥路2381号",
        "open_hours": "08:00 - 17:00",
        "price": 40,
        "original_price": 45,
        "tags": "可订今日,随时退,地铁直达",
        "image": "/assets/guides/zoo/cf50ead561f416975e94321a.jpg",
        "summary": "地铁10号线直达的老牌生态动物园，大熊猫、金丝猴、企鹅馆深受家庭喜爱。",
        "skus": [
            {"sku_id": "zoo_adult", "group": "门票", "name": "上海动物园成人门票", "price": 40, "orig": 45, "policy": "随时退 · 扫码入园", "note": "高性价比"},
            {"sku_id": "zoo_family", "group": "亲子票", "name": "上海动物园 2大1小家庭套票", "price": 98, "orig": 110, "policy": "随时退 · 含园区导览图", "note": "周末热卖"},
        ],
    },
    {
        "id": "tk_bj_universal",
        "name": "北京环球度假区",
        "city": "北京",
        "category": "景点门票",
        "level": "5A级主题乐园",
        "rank_badge": "北京必打卡 Top 1",
        "score": 4.8,
        "heat": 9.8,
        "review_count": 195400,
        "address": "北京市通州区京哈高速与东六环路交汇处西北角",
        "open_hours": "09:00 - 21:00",
        "price": 418,
        "original_price": 468,
        "tags": "可订今日,携程优选,刷身份证入园,哈利波特园区",
        "image": "/assets/guides/87ed823e04f243a45fc5f60a.jpg",
        "summary": "哈利·波特的魔法世界、变形金刚基地、小黄人乐园七大沉浸式主题景区。",
        "skus": [
            {"sku_id": "ubr_1d", "group": "一日票", "name": "北京环球影城指定单日门票（成人）", "price": 418, "orig": 468, "policy": "提前1日可退 · 刷身份证入园", "note": "热销TOP1"},
            {"sku_id": "ubr_express", "group": "优速通", "name": "单日门票 + 5项环球优速通套票", "price": 868, "orig": 960, "policy": "条件退 · 热门项目免排队", "note": "省时畅玩"},
        ],
    },
    {
        "id": "tk_bj_palace",
        "name": "故宫博物院（含深度人工讲解）",
        "city": "北京",
        "category": "人工讲解",
        "level": "5A世界文化遗产",
        "rank_badge": "北京必打卡 Top 2",
        "score": 4.9,
        "heat": 9.7,
        "review_count": 312500,
        "address": "北京市东城区景山前街4号",
        "open_hours": "08:30 - 16:30",
        "price": 128,
        "original_price": 158,
        "tags": "随时退,携程优选,金牌讲师,含无线耳麦",
        "image": "/assets/community/32366c0db9f16f62ab3339f9.jpg",
        "summary": "中轴线+东西六宫+珍宝馆3.5小时深度精讲，还原六百年紫禁城风云史。",
        "skus": [
            {"sku_id": "palace_guide_15", "group": "精品小团", "name": "故宫大门票 + 15人精品小团深度讲解（3.5小时）", "price": 128, "orig": 158, "policy": "使用前1天免费退 · 含耳麦", "note": "好评率99%"},
            {"sku_id": "palace_private", "group": "私家讲解", "name": "1-4人专属私家金牌讲师（含珍宝馆）", "price": 498, "orig": 560, "policy": "随时退 · 可自定义游览节奏", "note": "亲子/家庭推荐"},
        ],
    },
    {
        "id": "tk_bj_wall",
        "name": "八达岭长城（往返直通车+缆车）",
        "city": "北京",
        "category": "一日游",
        "level": "5A级景区",
        "rank_badge": "北京必打卡 Top 3",
        "score": 4.8,
        "heat": 9.2,
        "review_count": 108200,
        "address": "北京市延庆区G6京藏高速58号出口",
        "open_hours": "07:30 - 16:30",
        "price": 198,
        "original_price": 238,
        "tags": "可订今日,随时退,纯玩无购物",
        "image": "/assets/community/440dc8859b0111288569fb55.jpg",
        "summary": "市区地铁口一站直达景区登城口，赠送北八楼好汉碑打卡攻略。",
        "skus": [
            {"sku_id": "wall_bus", "group": "直通车套票", "name": "八达岭长城门票 + 市区往返空调直通车", "price": 118, "orig": 138, "policy": "随时退 · 0购物纯玩", "note": "轻松省心"},
            {"sku_id": "wall_cable", "group": "缆车套票", "name": "长城门票 + 往返直通车 + 往返北线缆车", "price": 258, "orig": 298, "policy": "随时退 · 老人小孩友好", "note": "直达北七楼"},
        ],
    },
    {
        "id": "tk_sy_atlantis",
        "name": "三亚亚特兰蒂斯水世界 & 水族馆",
        "city": "三亚",
        "category": "玩乐体验",
        "level": "海棠湾必玩地标",
        "rank_badge": "三亚必打卡 Top 1",
        "score": 4.8,
        "heat": 9.6,
        "review_count": 94210,
        "address": "三亚市海棠区海棠北路36号",
        "open_hours": "10:00 - 21:00",
        "price": 298,
        "original_price": 358,
        "tags": "可订今日,随时退,携程优选,亲子必玩",
        "image": "/assets/vacations/128185c3e550ae98bf22ec7e.jpg",
        "summary": "全年恒温水上滑道、放手一搏极速漂流与失落的空间巨型海底幕墙。",
        "skus": [
            {"sku_id": "sy_water", "group": "水世界", "name": "亚特兰蒂斯水世界成人全日票", "price": 298, "orig": 358, "policy": "随时退 · 刷脸快速入园", "note": "恒温水乐园"},
            {"sku_id": "sy_combo", "group": "双园联票", "name": "水世界 + 失落的空间水族馆双园联票", "price": 458, "orig": 528, "policy": "随时退 · 当日多次进出", "note": "立省70元"},
        ],
    },
    {
        "id": "tk_sy_wuzhizhou",
        "name": "三亚蜈支洲岛（含往返门船票）",
        "city": "三亚",
        "category": "一日游",
        "level": "5A级海岛景区",
        "rank_badge": "三亚必打卡 Top 2",
        "score": 4.7,
        "heat": 9.3,
        "review_count": 115600,
        "address": "三亚市海棠湾林旺镇后海村",
        "open_hours": "08:00 - 18:30",
        "price": 144,
        "original_price": 168,
        "tags": "可订今日,随时退,玻璃海潜水",
        "image": "/assets/vacations/cfd6e8226a278ea0e70cf27d.jpg",
        "summary": "清澈玻璃海、白沙滩与丰富潜水拖伞项目，被誉为中国马尔代夫。",
        "skus": [
            {"sku_id": "wzz_ferry", "group": "门船票", "name": "蜈支洲岛门票 + 往返豪华客船票", "price": 144, "orig": 168, "policy": "随时退 · 扫码登船", "note": "基础必买"},
            {"sku_id": "wzz_fun", "group": "海上畅玩", "name": "门船票 + 环岛电瓶车 + 珊瑚礁潜水体验", "price": 568, "orig": 680, "policy": "使用前免费退 · 专业教练一对一", "note": "潜海热选"},
        ],
    },
    {
        "id": "tk_hz_westlake",
        "name": "杭州西湖画舫游船（含三潭印月登岛）",
        "city": "杭州",
        "category": "玩乐体验",
        "level": "5A世界文化遗产",
        "rank_badge": "杭州必打卡 Top 1",
        "score": 4.8,
        "heat": 9.1,
        "review_count": 76300,
        "address": "杭州市西湖区湖滨二公园码头",
        "open_hours": "08:00 - 16:30",
        "price": 70,
        "original_price": 80,
        "tags": "可订今日,随时退,携程优选",
        "image": "/assets/guides/7423a63a4da727a711001f11.jpg",
        "summary": "乘仿古画舫泛舟西子湖，登小瀛洲打卡一元人民币背面同款三潭印月。",
        "skus": [
            {"sku_id": "hz_boat", "group": "画舫船票", "name": "西湖休闲画舫往返船票 + 三潭印月登岛门票", "price": 70, "orig": 80, "policy": "随时退 · 四大码头任选下船", "note": "经典必游"},
        ],
    },
    {
        "id": "tk_cd_panda",
        "name": "成都大熊猫繁育研究基地",
        "city": "成都",
        "category": "景点门票",
        "level": "4A级国宝基地",
        "rank_badge": "成都必打卡 Top 1",
        "score": 4.9,
        "heat": 9.5,
        "review_count": 164900,
        "address": "成都市成华区外北熊猫大道1375号",
        "open_hours": "07:30 - 18:00",
        "price": 55,
        "original_price": 65,
        "tags": "可订今日,随时退,看花花必去",
        "image": "/assets/guides/50790037cf18b767002b75f4.jpg",
        "summary": "近距离观赏顶流熊猫花花、幼年熊猫别墅及太阳产房，生态竹林漫步。",
        "skus": [
            {"sku_id": "cd_panda_ticket", "group": "上午场门票", "name": "大熊猫基地上午场门票 + 观光车电子票", "price": 85, "orig": 95, "policy": "随时退 · 刷身份证入园", "note": "上午最活跃"},
            {"sku_id": "cd_panda_guide", "group": "讲解套票", "name": "门票 + 2小时专业熊猫科普讲解", "price": 135, "orig": 158, "policy": "随时退 · 含耳麦", "note": "亲子首选"},
        ],
    },
]


CAR_SERVICES: list[dict[str, Any]] = [
    # 国内租车 (rental)
    {"id": "car_r_1", "mode": "rental", "region": "domestic", "city": "三亚", "pickup": "凤凰国际机场T1航站楼", "category": "经济轿车", "name": "大众朗逸 2025款", "spec": "三厢5座 | 自动 | 1.5L", "price": 98, "orig_price": 148, "vip_save": 28, "tags": "信用免押,可选无忧租,站内取还", "badge": "热租榜第1", "image": "/assets/mobile-cars/car_economy_sedan.jpg"},
    {"id": "car_r_2", "mode": "rental", "region": "domestic", "city": "三亚", "pickup": "凤凰国际机场T1航站楼", "category": "商务车", "name": "别克GL8 陆上公务舱", "spec": "商务7座 | 自动 | 2.0T", "price": 238, "orig_price": 328, "vip_save": 52, "tags": "信用免押,可选无忧租,7座家庭", "badge": "家庭首选", "image": "/assets/mobile-cars/car_business_mpv.jpg"},
    {"id": "car_r_3", "mode": "rental", "region": "domestic", "city": "三亚", "pickup": "海棠湾免税城取车点", "category": "新能源", "name": "特斯拉 Model Y 后驱版", "spec": "SUV 5座 | 纯电动 | 续航554km", "price": 268, "orig_price": 350, "vip_save": 45, "tags": "纯电动,满电交付,信用免押", "badge": "新能源热榜", "image": "/assets/mobile-cars/car_ev_sedan.jpg"},
    {"id": "car_r_4", "mode": "rental", "region": "domestic", "city": "上海", "pickup": "虹桥国际机场T2停车库", "category": "舒适轿车", "name": "丰田凯美瑞 双擎混动", "spec": "三厢5座 | 自动 | 2.0L混动", "price": 176, "orig_price": 236, "vip_save": 35, "tags": "信用免押,机场24h取还,省油", "badge": "商旅热租", "image": "/assets/mobile-cars/car_comfort_sedan.jpg"},
    {"id": "car_r_5", "mode": "rental", "region": "domestic", "city": "上海", "pickup": "浦东国际机场T2航站楼", "category": "SUV", "name": "坦克300 越野版", "spec": "SUV 5座 | 自动 | 2.0T四驱", "price": 248, "orig_price": 320, "vip_save": 40, "tags": "可选无忧租,免费取消,四驱", "badge": "周边自驾", "image": "/assets/mobile-cars/car_suv.jpg"},
    {"id": "car_r_6", "mode": "rental", "region": "domestic", "city": "北京", "pickup": "首都国际机场T3航站楼", "category": "豪华轿车", "name": "奔驰E300L 豪华型", "spec": "三厢5座 | 自动 | 2.0T", "price": 468, "orig_price": 598, "vip_save": 80, "tags": "信用免押,专人送车上门,高端商务", "badge": "豪华热榜", "image": "/assets/mobile-cars/car_luxury_sedan.jpg"},
    {"id": "car_r_7", "mode": "rental", "region": "domestic", "city": "成都", "pickup": "天府国际机场租车中心", "category": "SUV", "name": "丰田汉兰达 七座四驱", "spec": "SUV 7座 | 自动 | 2.5L混动", "price": 288, "orig_price": 368, "vip_save": 48, "tags": "川西自驾首选,信用免押,免费取消", "badge": "川西爆款", "image": "/assets/mobile-cars/car_suv.jpg"},
    {"id": "car_r_8", "mode": "rental", "region": "domestic", "city": "杭州", "pickup": "杭州东站西广场门店", "category": "新能源", "name": "比亚迪海豹 荣耀版", "spec": "三厢5座 | 纯电动 | 续航550km", "price": 158, "orig_price": 210, "vip_save": 30, "tags": "纯电动,满电交付,高铁站取车", "badge": "周末闪租", "image": "/assets/mobile-cars/car_ev_sedan.jpg"},
    # 境外租车 (overseas)
    {"id": "car_o_1", "mode": "rental", "region": "overseas", "city": "东京", "pickup": "成田国际机场T1柜台", "category": "经济轿车", "name": "丰田卡罗拉混动（日本右舵）", "spec": "5座 | 自动 | 免费中文导航", "price": 265, "orig_price": 340, "vip_save": 45, "tags": "免费驾照翻译件,7×24中文客服", "badge": "出境热选", "image": "/assets/mobile-cars/car_economy_sedan.jpg"},
    {"id": "car_o_2", "mode": "rental", "region": "overseas", "city": "洛杉矶", "pickup": "LAX机场 Alamo 门店", "category": "SUV", "name": "Jeep 牧马人 / 同组SUV", "spec": "SUV 5座 | 自动 | 含全险", "price": 398, "orig_price": 499, "vip_save": 70, "tags": "1号公路推荐,免费驾照翻译件", "badge": "美西爆款", "image": "/assets/mobile-cars/car_suv.jpg"},
    # 接送机/接送站 (transfer)
    {"id": "car_t_1", "mode": "transfer", "region": "domestic", "city": "上海", "pickup": "上海浦东国际机场", "category": "经济轿车", "name": "经济5座专车（接机/送机）", "spec": "最多3人 · 可放2件24寸行李", "price": 118, "orig_price": 148, "vip_save": 20, "tags": "航班延误免费等,举牌接机可选,一口价", "badge": "一口价", "image": "/assets/mobile-cars/car_economy_sedan.jpg"},
    {"id": "car_t_2", "mode": "transfer", "region": "domestic", "city": "上海", "pickup": "上海浦东国际机场", "category": "舒适轿车", "name": "舒适5座专车（凯美瑞/帕萨特级）", "spec": "最多4人 · 可放2件28寸行李", "price": 158, "orig_price": 195, "vip_save": 25, "tags": "免费等待90分钟,免费退改,五星司机", "badge": "好评99%", "image": "/assets/mobile-cars/car_comfort_sedan.jpg"},
    {"id": "car_t_3", "mode": "transfer", "region": "domestic", "city": "上海", "pickup": "上海浦东国际机场", "category": "商务车", "name": "商务7座专车（别克GL8）", "spec": "最多6人 · 可放4件28寸行李", "price": 218, "orig_price": 268, "vip_save": 35, "tags": "家庭/团队首选,航班延误免费等", "badge": "宽敞7座", "image": "/assets/mobile-cars/car_business_mpv.jpg"},
    {"id": "car_t_4", "mode": "transfer", "region": "domestic", "city": "北京", "pickup": "北京大兴国际机场", "category": "舒适轿车", "name": "舒适5座专车（大兴/首都接送）", "spec": "最多4人 · 含高速过路费", "price": 168, "orig_price": 210, "vip_save": 30, "tags": "一价全含,延误免费等,开电子发票", "badge": "商旅优选", "image": "/assets/mobile-cars/car_luxury_sedan.jpg"},
    {"id": "car_t_5", "mode": "transfer", "region": "domestic", "city": "三亚", "pickup": "三亚凤凰国际机场", "category": "商务车", "name": "三亚度假商务7座（直达亚龙湾/海棠湾）", "spec": "最多6人 · 免费提供儿童座椅", "price": 148, "orig_price": 188, "vip_save": 24, "tags": "一价全含,免费儿童座椅", "badge": "度假爆款", "image": "/assets/mobile-cars/car_business_mpv.jpg"},
    # 按天包车 (charter)
    {"id": "car_c_1", "mode": "charter", "region": "domestic", "city": "上海", "pickup": "上海市区/迪士尼/周边古镇全天包车", "category": "舒适轿车", "name": "上海1日专车司导（8小时100公里）", "spec": "舒适5座 · 中文金牌司导 · 路线随心定", "price": 498, "orig_price": 598, "vip_save": 60, "tags": "一价全含油费停车费,行程自由定制", "badge": "按天包车", "image": "/assets/mobile-cars/car_comfort_sedan.jpg"},
    {"id": "car_c_2", "mode": "charter", "region": "domestic", "city": "三亚", "pickup": "三亚环岛经典景点全天包车", "category": "商务车", "name": "三亚海景7座GL8包车（10小时150公里）", "spec": "商务7座 · 含南山寺+天涯海角+椰梦长廊", "price": 568, "orig_price": 680, "vip_save": 72, "tags": "0购物纯玩,中文司机兼向导", "badge": "三亚TOP1", "image": "/assets/mobile-cars/car_business_mpv.jpg"},
    {"id": "car_c_3", "mode": "charter", "region": "domestic", "city": "成都", "pickup": "成都-都江堰-青城山1日包车", "category": "SUV", "name": "川西舒适SUV包车（10小时200公里）", "spec": "SUV 5座 · 老司机领航 · 随走随停", "price": 598, "orig_price": 720, "vip_save": 80, "tags": "随时退改,含油费过路费", "badge": "川西人气", "image": "/assets/mobile-cars/car_suv.jpg"},
]


BUS_FERRY_ROUTES: list[dict[str, Any]] = [
    # 汽车票 (bus)
    {"id": "bf_bus_1", "service_type": "bus", "origin": "上海", "destination": "乌镇", "station": "上海南站长途客运站", "arrive_station": "乌镇汽车站", "depart_time": "08:20", "arrive_time": "10:10", "duration": "1时50分", "price": 58, "seats": 19, "vehicle": "豪华空调大巴"},
    {"id": "bf_bus_2", "service_type": "bus", "origin": "上海", "destination": "乌镇", "station": "上海客运总站", "arrive_station": "乌镇西栅直达点", "depart_time": "10:00", "arrive_time": "11:45", "duration": "1时45分", "price": 62, "seats": 12, "vehicle": "景区直通巴士"},
    {"id": "bf_bus_3", "service_type": "bus", "origin": "上海", "destination": "周庄", "station": "上海旅游集散中心", "arrive_station": "周庄古镇客运站", "depart_time": "09:00", "arrive_time": "10:30", "duration": "1时30分", "price": 45, "seats": 24, "vehicle": "直达快巴"},
    {"id": "bf_bus_4", "service_type": "bus", "origin": "上海", "destination": "杭州", "station": "上海虹桥西站", "arrive_station": "杭州客运中心", "depart_time": "09:30", "arrive_time": "11:50", "duration": "2时20分", "price": 75, "seats": 16, "vehicle": "高一级大巴"},
    {"id": "bf_bus_5", "service_type": "bus", "origin": "北京", "destination": "古北水镇", "station": "东直门外公交枢纽", "arrive_station": "古北水镇景区停车场", "depart_time": "09:00", "arrive_time": "11:00", "duration": "2时00分", "price": 48, "seats": 28, "vehicle": "旅游专线大巴"},
    {"id": "bf_bus_6", "service_type": "bus", "origin": "成都", "destination": "九寨沟", "station": "成都新南门车站", "arrive_station": "九寨沟景区客运站", "depart_time": "07:30", "arrive_time": "14:50", "duration": "7时20分", "price": 158, "seats": 9, "vehicle": "2+1陆地头等舱"},
    # 船票·游船 (ferry)
    {"id": "bf_ferry_1", "service_type": "ferry", "origin": "上海", "destination": "普陀山", "station": "南浦大桥客运站/沈家湾码头", "arrive_station": "普陀山客运码头", "depart_time": "08:00", "arrive_time": "12:15", "duration": "4时15分", "price": 238, "seats": 34, "vehicle": "车船联票·高速客轮"},
    {"id": "bf_ferry_2", "service_type": "ferry", "origin": "上海", "destination": "嵊泗列岛", "station": "沈家湾客运码头", "arrive_station": "李柱山码头", "depart_time": "09:20", "arrive_time": "10:15", "duration": "55分", "price": 95, "seats": 42, "vehicle": "高速客船"},
    {"id": "bf_ferry_3", "service_type": "ferry", "origin": "厦门", "destination": "鼓浪屿", "station": "邮轮中心厦鼓码头", "arrive_station": "三丘田码头", "depart_time": "09:10", "arrive_time": "09:30", "duration": "20分", "price": 35, "seats": 86, "vehicle": "豪华双层观光渡轮"},
    {"id": "bf_ferry_4", "service_type": "ferry", "origin": "厦门", "destination": "鼓浪屿", "station": "邮轮中心厦鼓码头", "arrive_station": "内厝澳码头", "depart_time": "10:30", "arrive_time": "10:50", "duration": "20分", "price": 50, "seats": 61, "vehicle": "豪华空调客船"},
    {"id": "bf_ferry_5", "service_type": "ferry", "origin": "北海", "destination": "涠洲岛", "station": "北海国际客运港", "arrive_station": "涠洲岛西角码头", "depart_time": "08:30", "arrive_time": "09:50", "duration": "1时20分", "price": 150, "seats": 50, "vehicle": "北游25号豪华客轮"},
    {"id": "bf_ferry_6", "service_type": "ferry", "origin": "深圳", "destination": "香港", "station": "蛇口邮轮母港", "arrive_station": "香港港澳码头", "depart_time": "10:00", "arrive_time": "10:50", "duration": "50分", "price": 140, "seats": 29, "vehicle": "跨境高速喷射船"},
    # 旅游专线 (shuttle)
    {"id": "bf_shuttle_1", "service_type": "shuttle", "origin": "上海", "destination": "上海迪士尼", "station": "人民广场新世界城", "arrive_station": "迪士尼西公交枢纽", "depart_time": "07:40", "arrive_time": "08:25", "duration": "45分", "price": 29, "seats": 30, "vehicle": "迪士尼直通快线"},
    {"id": "bf_shuttle_2", "service_type": "shuttle", "origin": "北京", "destination": "八达岭长城", "station": "前门箭楼发车点", "arrive_station": "八达岭登城口", "depart_time": "08:00", "arrive_time": "09:30", "duration": "1时30分", "price": 40, "seats": 22, "vehicle": "长城景区直通车"},
    # 机场跨城 (airport_bus)
    {"id": "bf_air_1", "service_type": "airport_bus", "origin": "上海浦东机场", "destination": "苏州", "station": "浦东机场T1/T2长途客运站", "arrive_station": "苏州园区现代大道", "depart_time": "11:00", "arrive_time": "13:10", "duration": "2时10分", "price": 88, "seats": 18, "vehicle": "机场跨城快线"},
    {"id": "bf_air_2", "service_type": "airport_bus", "origin": "上海浦东机场", "destination": "杭州", "station": "浦东机场T1/T2长途客运站", "arrive_station": "杭州武林门民航售票处", "depart_time": "13:30", "arrive_time": "16:15", "duration": "2时45分", "price": 115, "seats": 15, "vehicle": "机场跨城大巴"},
]


def apply_seed(conn: sqlite3.Connection) -> None:
    """Idempotently create and populate mobile-exclusive tables in seed.db."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS scenic_tickets (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            city TEXT NOT NULL,
            category TEXT NOT NULL,
            level TEXT NOT NULL,
            rank_badge TEXT NOT NULL,
            score REAL NOT NULL,
            heat REAL NOT NULL,
            review_count INTEGER NOT NULL,
            address TEXT NOT NULL,
            open_hours TEXT NOT NULL,
            price INTEGER NOT NULL,
            original_price INTEGER NOT NULL,
            tags TEXT NOT NULL,
            image TEXT NOT NULL,
            summary TEXT NOT NULL,
            skus_json TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS car_services (
            id TEXT PRIMARY KEY,
            mode TEXT NOT NULL,
            region TEXT NOT NULL,
            city TEXT NOT NULL,
            pickup TEXT NOT NULL,
            category TEXT NOT NULL,
            name TEXT NOT NULL,
            spec TEXT NOT NULL,
            price INTEGER NOT NULL,
            orig_price INTEGER NOT NULL,
            vip_save INTEGER NOT NULL,
            tags TEXT NOT NULL,
            badge TEXT NOT NULL,
            image TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS bus_ferry_routes (
            id TEXT PRIMARY KEY,
            service_type TEXT NOT NULL,
            origin TEXT NOT NULL,
            destination TEXT NOT NULL,
            station TEXT NOT NULL,
            arrive_station TEXT NOT NULL,
            depart_time TEXT NOT NULL,
            arrive_time TEXT NOT NULL,
            duration TEXT NOT NULL,
            price INTEGER NOT NULL,
            seats INTEGER NOT NULL,
            vehicle TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS mobile_state (
            id INTEGER PRIMARY KEY,
            daily_signed_in INTEGER NOT NULL DEFAULT 0,
            checkin_orders_json TEXT NOT NULL DEFAULT '{}'
        );
        """
    )

    conn.execute("DELETE FROM scenic_tickets")
    for item in SCENIC_TICKETS:
        conn.execute(
            """
            INSERT INTO scenic_tickets (
                id, name, city, category, level, rank_badge, score, heat,
                review_count, address, open_hours, price, original_price,
                tags, image, summary, skus_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item["id"],
                item["name"],
                item["city"],
                item["category"],
                item["level"],
                item["rank_badge"],
                item["score"],
                item["heat"],
                item["review_count"],
                item["address"],
                item["open_hours"],
                item["price"],
                item["original_price"],
                item["tags"],
                item["image"],
                item["summary"],
                json.dumps(item["skus"], ensure_ascii=False),
            ),
        )

    conn.execute("DELETE FROM car_services")
    for car in CAR_SERVICES:
        conn.execute(
            """
            INSERT INTO car_services (
                id, mode, region, city, pickup, category, name, spec,
                price, orig_price, vip_save, tags, badge, image
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                car["id"],
                car["mode"],
                car["region"],
                car["city"],
                car["pickup"],
                car["category"],
                car["name"],
                car["spec"],
                car["price"],
                car["orig_price"],
                car["vip_save"],
                car["tags"],
                car["badge"],
                car["image"],
            ),
        )

    conn.execute("DELETE FROM bus_ferry_routes")
    for bf in BUS_FERRY_ROUTES:
        conn.execute(
            """
            INSERT INTO bus_ferry_routes (
                id, service_type, origin, destination, station, arrive_station,
                depart_time, arrive_time, duration, price, seats, vehicle
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                bf["id"],
                bf["service_type"],
                bf["origin"],
                bf["destination"],
                bf["station"],
                bf["arrive_station"],
                bf["depart_time"],
                bf["arrive_time"],
                bf["duration"],
                bf["price"],
                bf["seats"],
                bf["vehicle"],
            ),
        )

    conn.execute("DELETE FROM mobile_state")
    conn.execute(
        "INSERT INTO mobile_state (id, daily_signed_in, checkin_orders_json) VALUES (1, 0, '{}')"
    )

    # Ensure city travel_guides use authentic wide landmark scenery matching post headlines 1-to-1
    guide_imgs = {
        "上海": "/assets/vacations/a93890ddd46416f85271621c.jpg",
        "北京": "/assets/community/32366c0db9f16f62ab3339f9.jpg",
        "三亚": "/assets/vacations/128185c3e550ae98bf22ec7e.jpg",
        "杭州": "/assets/guides/7423a63a4da727a711001f11.jpg",
        "成都": "/assets/guides/50790037cf18b767002b75f4.jpg",
        "广州": "/assets/hotels/2442da03cf8fe5d596a63cc8.jpg",
        "西安": "/assets/community/440dc8859b0111288569fb55.jpg",
        "厦门": "/assets/vacations/cfd6e8226a278ea0e70cf27d.jpg",
    }
    for g_city, g_img in guide_imgs.items():
        conn.execute("UPDATE travel_guides SET hero_image = ? WHERE city = ?", (g_img, g_city))

    # Upgrade top Shanghai hotel thumbnails to authentic facades/guestrooms (zero watermarks, 1:1 entity match!)
    hotel_img_fixes = [
        (131955233, "/assets/hotels/4088bd5f01c901cd92ba3ca8.webp"),  # 船长五号青年酒店 official facade
        (6245432, "/assets/hotels/08624dbe1f5648b693bcc002.jpg"),     # 上海静安CitiGO欢阁酒店 clean designer guestroom
        (15330994, "/assets/hotels/0b0966c4e89996e0aa291ffa.jpg"),    # 上海姚季酒店 LITERAL official YAOJI HOTEL facade!
    ]
    for hid, himg in hotel_img_fixes:
        conn.execute("UPDATE hotels SET image = ? WHERE id = ?", (himg, hid))
    conn.execute(
        "UPDATE hotels SET image = '/assets/hotels/08624dbe1f5648b693bcc002.jpg' WHERE image LIKE '%4618853eb7df93%' OR image LIKE '%7a83cb136e38f9%'"
    )

    # Ensure Beijing -> Shanghai has 5 realistic direct flights (row 3 = CZ8889 Pearl Economy matching APK!)
    extra_flights = [
        (901, "CZ8889", "南方航空", "北京", "上海", "北京大兴", "上海浦东T2", "20:30", "22:50", 140, 648, 1820, 1, 1, "96%", "空客A320(中)", "近期热卖"),
        (902, "HU7611", "海南航空", "北京", "上海", "北京首都T2", "上海浦东T2", "15:55", "18:20", 145, 615, 1890, 1, 1, "94%", "波音737(中)", "精品快线"),
    ]
    for ef in extra_flights:
        conn.execute(
            """
            INSERT OR REPLACE INTO flights (
                id, service, carrier, origin, destination, origin_airport, destination_airport,
                departure, arrival, duration, price, business_price, available, direct,
                ontime_rate, aircraft, discount_tag
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ef,
        )
