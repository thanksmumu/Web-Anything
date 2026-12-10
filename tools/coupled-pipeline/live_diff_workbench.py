#!/usr/bin/env python3
"""
Side-by-Side Live Comparison & Infinite-Depth Explorer Workbench.

Left pane  : Local Web-Anything replica (live interactive iframe + pixel/DOM telemetry).
Right pane : Real authenticated target website (Playwright persistent/storage-state capture
             + live infinite-depth BFS explorer + paired real-browser dual-window mode).

Usage:
  python tools/coupled-pipeline/live_diff_workbench.py \
    --site-id ctrip \
    --local-url http://127.0.0.1:5189 \
    --real-origin https://www.ctrip.com \
    --storage-state /path/to/storage_state.json \
    --evidence-dir /path/to/ctrip_web_v4_evidence \
    --work-dir /path/to/diff_workbench_data \
    --port 5191
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import queue
import re
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urljoin, urlparse

from flask import Flask, jsonify, render_template_string, request, send_file

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))
if str(REPO_ROOT / "tools" / "coupled-pipeline") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "tools" / "coupled-pipeline"))

import preflight_visual_diff as pvd  # noqa: E402
from webanything.browser_worker import canonical_local_route  # noqa: E402
from webanything.capture_quality import (  # noqa: E402
    EXCLUDED_FROM_VISUAL_MEAN_STATUSES as EXCLUDED_FROM_MEAN_STATUSES,
    evaluate_pair_capture_quality,
    is_known_qr_boundary_url,
)
from webanything.web_graph_explorer import is_low_value_seo_url  # noqa: E402


# Safe non-destructive filter: never click payment, submit-order, delete, or logout controls on real sites
DANGEROUS_TEXT_RE = re.compile(
    r"(支付|付款|下单|提交订单|立即预订|确认预订|删除|注销|退出登录|退出账号|解绑|取消订单|退款|充值|提现|pay\s*now|checkout|logout|sign\s*out|delete)",
    re.I,
)
AUTH_WALL_HOST_RE = re.compile(r"(passport|login|signin|auth)\.", re.I)

# Curated comprehensive Ctrip seed pairs covering L0 channels + deep L1/L2 transactional pages
CTRIP_SEED_PAIRS: list[dict[str, Any]] = [
    {"id": "home", "label": "首页", "channel": "首页", "depth": 0, "local_path": "/", "real_url": "https://www.ctrip.com/"},
    {"id": "hotels_home", "label": "酒店首页", "channel": "酒店", "depth": 0, "local_path": "/hotels", "real_url": "https://hotels.ctrip.com/"},
    {"id": "hotels_list_sh", "label": "上海酒店列表", "channel": "酒店", "depth": 1, "local_path": "/hotels/results?destination=%E4%B8%8A%E6%B5%B7", "real_url": "https://hotels.ctrip.com/hotels/list?city=2"},
    {"id": "hotels_dir", "label": "酒店导航目录", "channel": "酒店", "depth": 1, "local_path": "/hotels/jiudian", "real_url": "https://hotels.ctrip.com/jiudian/"},
    {"id": "flights_home", "label": "机票首页", "channel": "机票", "depth": 0, "local_path": "/flights", "real_url": "https://flights.ctrip.com/online/channel/domestic"},
    {"id": "flights_list", "label": "上海→北京机票列表", "channel": "机票", "depth": 1, "local_path": "/flights/results?origin=%E4%B8%8A%E6%B5%B7&destination=%E5%8C%97%E4%BA%AC&date=2026-11-04&trip=oneway", "real_url": "https://flights.ctrip.com/online/list/oneway-sha-bjs?depdate=2026-12-20"},
    {"id": "flights_actualtime", "label": "航班动态查询", "channel": "机票", "depth": 1, "local_path": "/flights/actualtime/search", "real_url": "https://flights.ctrip.com/actualtime/search"},
    {"id": "trains_home", "label": "火车票首页", "channel": "火车票", "depth": 0, "local_path": "/trains", "real_url": "https://trains.ctrip.com/"},
    {"id": "vacations_home", "label": "旅游度假首页", "channel": "旅游", "depth": 0, "local_path": "/vacations", "real_url": "https://vacations.ctrip.com/"},
    {"id": "vacations_group", "label": "跟团游频道", "channel": "旅游", "depth": 1, "local_path": "/vacations/grouptravel", "real_url": "https://vacations.ctrip.com/grouptravel"},
    {"id": "attractions_home", "label": "门票·活动", "channel": "门票", "depth": 0, "local_path": "/attractions", "real_url": "https://piao.ctrip.com/"},
    {"id": "buses_home", "label": "汽车票", "channel": "汽车船票", "depth": 0, "local_path": "/buses", "real_url": "https://bus.ctrip.com/"},
    {"id": "ferries_home", "label": "船票", "channel": "汽车船票", "depth": 0, "local_path": "/ferries", "real_url": "https://ship.ctrip.com/ship"},
    {"id": "cars_rental", "label": "国内租车", "channel": "用车", "depth": 0, "local_path": "/cars/rental", "real_url": "https://car.ctrip.com/zuche/landing"},
    {"id": "guides_shanghai", "label": "上海旅游攻略", "channel": "攻略社区", "depth": 1, "local_path": "/guides/shanghai", "real_url": "https://you.ctrip.com/place/shanghai2.html"},
    {"id": "you_asks", "label": "旅游知识问答", "channel": "攻略社区", "depth": 1, "local_path": "/you/asks", "real_url": "https://you.ctrip.com/asks"},
    {"id": "you_travels", "label": "中国游记攻略", "channel": "攻略社区", "depth": 1, "local_path": "/you/travels", "real_url": "https://you.ctrip.com/travels"},
    {"id": "you_members", "label": "社区个人主页", "channel": "攻略社区", "depth": 1, "local_path": "/you/members", "real_url": "https://you.ctrip.com/members"},
    {"id": "gifts_home", "label": "携程礼品卡", "channel": "礼品卡", "depth": 0, "local_path": "/gifts", "real_url": "https://lipin.ctrip.com/"},
    {"id": "gifts_enterprise", "label": "礼品卡企业采购", "channel": "礼品卡", "depth": 1, "local_path": "/gifts/enterprise", "real_url": "https://lipin.ctrip.com/lipinonline/static/intentional"},
    {"id": "corporate_home", "label": "携程企业商旅", "channel": "企业商旅", "depth": 0, "local_path": "/corporate", "real_url": "https://ct.ctrip.com/"},
    {"id": "my_home", "label": "我的携程首页", "channel": "个人中心", "depth": 0, "local_path": "/my/home", "real_url": "https://my.ctrip.com/myinfo/home"},
    {"id": "my_orders", "label": "全部订单", "channel": "个人中心", "depth": 1, "local_path": "/orders", "real_url": "https://my.ctrip.com/myorder/all"},
    {"id": "my_messages", "label": "我的消息", "channel": "个人中心", "depth": 1, "local_path": "/my/messages", "real_url": "https://messagelist.ctrip.com/message/message/messagelist"},
    {"id": "my_coupons", "label": "我的优惠券", "channel": "个人中心", "depth": 1, "local_path": "/my/coupons", "real_url": "https://smarket.ctrip.com/promocode/index.html"},
    {"id": "my_points", "label": "我的积分", "channel": "个人中心", "depth": 1, "local_path": "/my/points", "real_url": "https://sinfo.ctrip.com/MyInfo/AccountCenter/MineMileage.aspx"},
    {"id": "my_wallet", "label": "我的钱包", "channel": "个人中心", "depth": 1, "local_path": "/my/wallet", "real_url": "https://secure.ctrip.com/webwallet/index"},
    {"id": "my_favorites", "label": "我的收藏", "channel": "个人中心", "depth": 1, "local_path": "/my/favorites", "real_url": "https://my.ctrip.com/favorite/myfav"},
    {"id": "my_passengers", "label": "常用旅客信息", "channel": "个人中心", "depth": 1, "local_path": "/my/passengers", "real_url": "https://my.ctrip.com/Home/Passenger/PassengerList.aspx"},
    {"id": "my_address", "label": "常用地址", "channel": "个人中心", "depth": 1, "local_path": "/my/address", "real_url": "https://my.ctrip.com/Home/Address/AddressList.aspx"},
    {"id": "my_invoice", "label": "发票抬头", "channel": "个人中心", "depth": 1, "local_path": "/my/invoice", "real_url": "https://my.ctrip.com/Home/Invoice/InvoiceList.aspx"},
    {"id": "my_profile", "label": "个人信息", "channel": "个人中心", "depth": 1, "local_path": "/my/profile", "real_url": "https://sinfo.ctrip.com/MyInfo/AccountCenter/UserInfoUpdate.aspx"},
    {"id": "help_home", "label": "帮助中心", "channel": "客服帮助", "depth": 0, "local_path": "/help", "real_url": "https://help.ctrip.com/"},
    {"id": "kefu_home", "label": "客服中心", "channel": "客服帮助", "depth": 0, "local_path": "/customer-service", "real_url": "https://kefu.ctrip.com/index"},
]

BILIBILI_SEED_PAIRS: list[dict[str, Any]] = [
    {"id": "home", "label": "B站首页", "channel": "首页", "depth": 0, "local_path": "/", "real_url": "https://www.bilibili.com/"},
    {"id": "popular_all", "label": "综合热门", "channel": "热门", "depth": 0, "local_path": "/popular", "real_url": "https://www.bilibili.com/v/popular/all"},
    {"id": "popular_weekly", "label": "每周必看", "channel": "热门", "depth": 1, "local_path": "/v/popular/weekly", "real_url": "https://www.bilibili.com/v/popular/weekly"},
    {"id": "popular_history", "label": "入站必刷", "channel": "热门", "depth": 1, "local_path": "/v/popular/history", "real_url": "https://www.bilibili.com/v/popular/history"},
    {"id": "popular_rank", "label": "全站排行榜", "channel": "排行榜", "depth": 0, "local_path": "/v/popular/rank/all", "real_url": "https://www.bilibili.com/v/popular/rank/all"},
    {"id": "popular_music", "label": "全站音乐榜", "channel": "热门", "depth": 1, "local_path": "/v/popular/music", "real_url": "https://www.bilibili.com/v/popular/music"},
    {"id": "anime_home", "label": "番剧频道", "channel": "番剧", "depth": 0, "local_path": "/anime", "real_url": "https://www.bilibili.com/anime"},
    {"id": "guochuang_home", "label": "国创频道", "channel": "番剧", "depth": 1, "local_path": "/guochuang", "real_url": "https://www.bilibili.com/guochuang"},
    {"id": "movie_home", "label": "电影频道", "channel": "影视", "depth": 1, "local_path": "/movie", "real_url": "https://www.bilibili.com/movie"},
    {"id": "live_home", "label": "B站直播", "channel": "直播", "depth": 0, "local_path": "/live", "real_url": "https://live.bilibili.com/"},
    {"id": "search_python", "label": "搜索结果页", "channel": "搜索", "depth": 1, "local_path": "/search?keyword=AI", "real_url": "https://search.bilibili.com/all?keyword=AI"},
    {"id": "video_detail", "label": "视频播放页", "channel": "视频播放", "depth": 1, "local_path": "/video/BV1Y11kzrEMd", "real_url": "https://www.bilibili.com/video/BV1GJ411x7h7/"},
    {"id": "channel_game", "label": "游戏分区", "channel": "分区", "depth": 1, "local_path": "/channel/%E6%B8%B8%E6%88%8F", "real_url": "https://www.bilibili.com/v/game"},
    {"id": "channel_tech", "label": "科技数码分区", "channel": "分区", "depth": 1, "local_path": "/channel/%E7%A7%91%E6%8A%80%E6%95%B0%E7%A0%81", "real_url": "https://www.bilibili.com/v/tech"},
    {"id": "channel_music", "label": "音乐分区", "channel": "分区", "depth": 1, "local_path": "/channel/%E9%9F%B3%E4%B9%90", "real_url": "https://www.bilibili.com/v/music"},
    {"id": "channel_food", "label": "美食分区", "channel": "分区", "depth": 1, "local_path": "/channel/%E7%BE%8E%E9%A3%9F", "real_url": "https://www.bilibili.com/v/food"},
    {"id": "read_home", "label": "专栏频道", "channel": "专栏", "depth": 1, "local_path": "/read", "real_url": "https://www.bilibili.com/read/home"},
    {"id": "cheese_home", "label": "B站课堂", "channel": "课堂", "depth": 1, "local_path": "/cheese", "real_url": "https://www.bilibili.com/cheese"},
    {"id": "mall_home", "label": "会员购", "channel": "会员购", "depth": 1, "local_path": "/mall", "real_url": "https://show.bilibili.com/platform/home.html"},
    {"id": "vip_home", "label": "大会员中心", "channel": "大会员", "depth": 0, "local_path": "/vip", "real_url": "https://account.bilibili.com/big"},
]

FEISHU_SEED_PAIRS: list[dict[str, Any]] = [
    {"id": "messenger", "label": "飞书消息", "channel": "消息", "depth": 0, "local_path": "/", "real_url": "https://www.feishu.cn/next/messenger"},
    {"id": "docs", "label": "飞书云文档", "channel": "云文档", "depth": 0, "local_path": "/docs", "real_url": "https://www.feishu.cn/drive/home"},
    {"id": "wiki", "label": "飞书知识库", "channel": "云文档", "depth": 1, "local_path": "/wiki", "real_url": "https://www.feishu.cn/wiki"},
    {"id": "calendar", "label": "飞书日历", "channel": "日历", "depth": 0, "local_path": "/calendar", "real_url": "https://www.feishu.cn/calendar/week"},
    {"id": "workplace", "label": "飞书工作台", "channel": "工作台", "depth": 0, "local_path": "/workplace", "real_url": "https://www.feishu.cn/next/workplace"},
    {"id": "contacts", "label": "飞书通讯录", "channel": "通讯录", "depth": 0, "local_path": "/contacts", "real_url": "https://www.feishu.cn/next/contacts"},
    {"id": "tasks", "label": "飞书任务", "channel": "任务", "depth": 0, "local_path": "/tasks", "real_url": "https://www.feishu.cn/next/task/my-tasks"},
    {"id": "mail", "label": "飞书邮箱", "channel": "邮箱", "depth": 0, "local_path": "/mail", "real_url": "https://www.feishu.cn/mail"},
    {"id": "base", "label": "多维表格", "channel": "多维表格", "depth": 1, "local_path": "/base", "real_url": "https://www.feishu.cn/base"},
]

TELEMETRY_JS = r"""() => {
  const isVis = (el) => {
    if (!el) return false;
    const st = getComputedStyle(el);
    if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) return false;
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1;
  };
  const clean = (s) => (s || '').replace(/\s+/g, ' ').trim();
  const textOf = (el) => clean(el.innerText || el.textContent || el.getAttribute('aria-label') || el.getAttribute('placeholder') || el.value || '');
  const uniq = (arr, limit=40) => {
    const out = [], seen = new Set();
    for (const x of arr) {
      const k = clean(x).slice(0, 48);
      if (!k || seen.has(k)) continue;
      seen.add(k);
      out.push(k);
      if (out.length >= limit) break;
    }
    return out;
  };

  const headings = uniq(Array.from(document.querySelectorAll('h1,h2,h3,[class*="title"],[class*="Title"]')).filter(isVis).map(textOf), 30);
  const tabs = uniq(Array.from(document.querySelectorAll('[role="tab"],[class*="tab"] li,[class*="tab"] a,[class*="Tab"] button')).filter(isVis).map(textOf).filter(t => t.length <= 24), 30);
  const buttons = uniq(Array.from(document.querySelectorAll('button,input[type="submit"],input[type="button"],[role="button"]')).filter(isVis).map(textOf).filter(t => t.length <= 28), 40);
  const inputs = uniq(Array.from(document.querySelectorAll('input:not([type="hidden"]),select,textarea')).filter(isVis).map(el => el.getAttribute('placeholder') || el.getAttribute('aria-label') || el.name || el.type), 30);
  const filters = uniq(Array.from(document.querySelectorAll('[class*="filter"] a,[class*="filter"] button,[class*="filter"] label,[class*="Filter"] span,[class*="checkbox"],input[type="checkbox"]')).filter(isVis).map(textOf).filter(t => t.length >= 2 && t.length <= 24), 40);

  const visibleImgs = Array.from(document.querySelectorAll('img')).filter(isVis);
  const brokenImgs = visibleImgs.filter(im => !im.complete || im.naturalWidth === 0).length;
  const formsCount = document.querySelectorAll('form').length;
  const links = [];
  const seenHref = new Set();
  for (const a of document.querySelectorAll('a[href]')) {
    if (!isVis(a)) continue;
    const raw = (a.getAttribute('href') || '').trim();
    if (!raw || raw.startsWith('#') || raw.startsWith('javascript:')) continue;
    let abs = '';
    try { abs = new URL(raw, location.href).href; } catch { continue; }
    const norm = abs.split('#')[0];
    if (seenHref.has(norm)) continue;
    seenHref.add(norm);
    links.push({ url: norm, label: textOf(a).slice(0, 48) });
    if (links.length >= 200) break;
  }

  return {
    final_url: location.href,
    title: clean(document.title),
    body_text: clean(document.body ? document.body.innerText : '').slice(0, 20000),
    scroll_height: document.documentElement ? document.documentElement.scrollHeight : 0,
    scroll_width: document.documentElement ? document.documentElement.scrollWidth : 0,
    overflow_px: Math.max(0, (document.documentElement ? document.documentElement.scrollWidth : 0) - window.innerWidth),
    counts: {
      headings: headings.length,
      tabs: tabs.length,
      buttons: buttons.length,
      inputs: inputs.length,
      filters: filters.length,
      forms: formsCount,
      visible_imgs: visibleImgs.length,
      broken_imgs: brokenImgs,
      visible_links: links.length,
    },
    headings,
    tabs,
    buttons,
    inputs,
    filters,
    links,
  };
}"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _slug_for_url(url: str) -> str:
    h = hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]
    p = urlparse(url)
    host_prefix = (p.hostname or "site").split(".")[0]
    path_slug = re.sub(r"[^a-zA-Z0-9]+", "_", p.path.strip("/"))[:36] or "home"
    return f"{host_prefix}_{path_slug}_{h}".lower()


def _channel_for_url(url: str) -> str:
    low = url.lower()
    if "bilibili.com" in low:
        if "live.bilibili.com" in low:
            return "直播"
        if "search.bilibili.com" in low:
            return "搜索"
        if "show.bilibili.com" in low or "mall.bilibili.com" in low:
            return "会员购"
        if "manga.bilibili.com" in low:
            return "漫画"
        if "game.bilibili.com" in low:
            return "游戏中心"
        if "/match" in low or "/v/game/match" in low:
            return "赛事"
        if "t.bilibili.com" in low:
            return "动态"
        if "space.bilibili.com" in low:
            return "个人空间"
        if "member.bilibili.com" in low:
            return "创作中心"
        if "message.bilibili.com" in low:
            return "消息"
        if "account.bilibili.com" in low:
            return "大会员"
        if "/v/popular/rank" in low:
            return "排行榜"
        if "/v/popular" in low:
            return "热门"
        if "/video/" in low:
            return "视频播放"
        if any(k in low for k in ("/anime", "/guochuang", "/bangumi")):
            return "番剧"
        if any(k in low for k in ("/movie", "/tv", "/documentary", "/variety")):
            return "影视"
        if "/read" in low:
            return "专栏"
        if "/cheese" in low:
            return "课堂"
        if "/v/" in low or "/c/" in low or "/channel/" in low:
            return "分区"
        return "首页"
    if "feishu.cn" in low or "larksuite.com" in low:
        if "/minutes" in low:
            return "妙记"
        if "/okr" in low:
            return "OKR"
        if "/drive" in low or "/docs" in low or "/docx" in low or "/wiki" in low:
            return "云文档"
        if "/calendar" in low:
            return "日历"
        if "/workplace" in low:
            return "工作台"
        if "/contacts" in low:
            return "通讯录"
        if "/task" in low:
            return "任务"
        if "/mail" in low:
            return "邮箱"
        if "/meeting" in low or "/vc" in low:
            return "会议"
        if "/approval" in low:
            return "审批"
        if "/base" in low:
            return "多维表格"
        return "消息"
    if "hotels.ctrip.com" in low or "/hotels" in low:
        return "酒店"
    if "flights.ctrip.com" in low or "/flights" in low:
        return "机票"
    if "trains.ctrip.com" in low or "/trains" in low:
        return "火车票"
    if "vacations.ctrip.com" in low or "cruise.ctrip.com" in low or "/vacations" in low:
        return "旅游"
    if "piao.ctrip.com" in low or "huodong.ctrip.com" in low or "/attractions" in low:
        return "门票"
    if "bus.ctrip.com" in low or "ship.ctrip.com" in low or "/buses" in low or "/ferries" in low:
        return "汽车船票"
    if "car.ctrip.com" in low or "/cars" in low:
        return "用车"
    if "you.ctrip.com" in low or "/you/" in low or "/guides" in low:
        return "攻略社区"
    if "lipin.ctrip.com" in low or "/gifts" in low:
        return "礼品卡"
    if "ct.ctrip.com" in low or "/corporate" in low:
        return "企业商旅"
    if any(k in low for k in ("my.ctrip.com", "sinfo.ctrip.com", "smarket.ctrip.com", "secure.ctrip.com", "messagelist.ctrip.com", "/my/", "/orders")):
        return "个人中心"
    if "help.ctrip.com" in low or "kefu.ctrip.com" in low or "/help" in low or "/customer-service" in low:
        return "客服帮助"
    return "首页/其他"


def map_real_url_to_local_path(
    real_url: str,
    real_origin: str,
    *,
    site_id: str | None = None,
) -> tuple[str | None, str]:
    """Map an arbitrary discovered real URL to a local replica route, or None if unimplemented.

    Uses the Ctrip adapter for Ctrip domains and falls back to Web-Anything's generic
    `canonical_local_route()` mapping for any other website.
    """
    parsed = urlparse(real_url)
    host = (parsed.hostname or "").lower()
    path = (parsed.path or "/").rstrip("/") or "/"
    low_path = path.lower()
    qs = parse_qs(parsed.query)

    # Generic fallback + site adapters for non-Ctrip sites
    is_bilibili = (site_id == "bilibili") or host == "bilibili.com" or host.endswith(".bilibili.com")
    if is_bilibili:
        if host in ("www.bilibili.com", "bilibili.com"):
            if low_path in ("/", "/index.html"):
                return "/", "exact_home"
            if low_path.startswith("/v/popular/rank"):
                part = low_path.split("/v/popular/rank", 1)[1].strip("/") or "all"
                return f"/v/popular/rank/{part}", "exact_rank"
            if low_path.startswith("/v/popular/"):
                tab = low_path.split("/v/popular/", 1)[1].strip("/").split("/")[0] or "all"
                return (f"/v/popular/{tab}" if tab != "all" else "/popular"), "exact_popular"
            if low_path.startswith("/v/game/match/singledata/"):
                mid = re.sub(r"\D+", "", low_path.split("/singledata/", 1)[1]) or "37893"
                return f"/match/detail/{mid}", "exact_match_detail"
            if low_path.startswith("/v/game/match/competition"):
                return "/match/competition", "exact_match_comp"
            if low_path.startswith("/v/game/match") or low_path.startswith("/match"):
                return "/match", "exact_match"
            if low_path.startswith("/anime/index"):
                return "/anime/index", "exact_anime_index"
            if low_path.startswith("/bangumi/play/"):
                return "/bangumi/play/ep8468422", "exact_bangumi_play"
            if low_path.startswith("/bangumi/media/"):
                return "/bangumi/media/md28228775", "exact_bangumi_media"
            if low_path.startswith("/anime") or low_path.startswith("/bangumi"):
                return "/anime", "exact_anime"
            if low_path.startswith("/guochuang"):
                return "/guochuang", "exact_guochuang"
            if low_path.startswith("/movie"):
                return "/movie", "exact_movie"
            if low_path.startswith("/tv"):
                return "/tv", "exact_tv"
            if low_path.startswith("/documentary"):
                return "/documentary", "exact_documentary"
            if low_path.startswith("/variety"):
                return "/variety", "exact_variety"
            if low_path.startswith("/video/"):
                return "/video/BV1Y11kzrEMd", "mapped_video"
            if low_path.startswith("/read"):
                return "/read", "exact_read"
            if low_path.startswith("/cheese"):
                return "/cheese", "exact_cheese"
            if low_path.startswith("/v/topic/detail"):
                tid = (qs.get("topic_id") or ["134242"])[0]
                return f"/topic/{tid}", "exact_topic"
            if low_path.startswith("/v/customer-service"):
                return "/customer-service", "exact_customer_service"
            if low_path.startswith("/blackroom/notice"):
                return "/blackroom/notice", "exact_blackroom_notice"
            if low_path.startswith("/blackroom"):
                return "/blackroom", "exact_blackroom"
            if low_path.startswith("/blackboard/x/act_list") or low_path.startswith("/blackboard/topic_list"):
                return "/activity", "exact_activity"
            if low_path.startswith("/bubble/"):
                return "/bubble", "exact_bubble"
            if low_path.startswith("/opus/"):
                return "/opus/1131342502318571528", "exact_opus"
            if low_path.startswith("/list/"):
                return "/list/popular-mix", "exact_list"
            if low_path.startswith("/judgement"):
                return "/judgement", "exact_judgement"
            if low_path.startswith("/festival"):
                return "/festival", "exact_festival"
            if low_path.startswith("/html/"):
                return "/html/aboutUs.html", "exact_about"
            if low_path.startswith("/v/") or low_path.startswith("/c/"):
                prefix = "/v/" if low_path.startswith("/v/") else "/c/"
                seg = low_path.split(prefix, 1)[1].strip("/").split("/")[0]
                v_map = {
                    "douga": "动画", "music": "音乐", "dance": "舞蹈", "game": "游戏",
                    "knowledge": "知识", "tech": "科技数码", "sports": "体育运动", "car": "汽车",
                    "life": "VLOG", "food": "美食", "kichiku": "鬼畜", "fashion": "时尚美妆",
                    "ent": "娱乐", "cinephile": "影视", "information": "资讯", "shortplay": "小剧场",
                }
                ch = v_map.get(seg, "动画")
                return f"/channel/{quote(ch)}", "mapped_channel"
            if low_path.startswith("/account/history") or low_path == "/history" or low_path.startswith("/history/"):
                return "/history", "exact_history"
        if host == "manga.bilibili.com":
            if "/detail/" in low_path:
                return "/manga/detail/mc26444", "exact_manga_detail"
            if "/classify" in low_path:
                return "/manga?tab=cat", "exact_manga_cat"
            if "/ranking" in low_path:
                return "/manga?tab=rank", "exact_manga_rank"
            if "/updates" in low_path:
                return "/manga?tab=update", "exact_manga_update"
            if "/account-center" in low_path:
                return "/manga?tab=mine", "exact_manga_mine"
            return "/manga", "exact_manga"
        if host == "game.bilibili.com":
            if "/ranks" in low_path:
                return "/game/ranks", "exact_game_ranks"
            if "/discover" in low_path or "/topic" in low_path:
                return "/game/discover", "exact_game_discover"
            if "/mine" in low_path:
                return "/game/mine", "exact_game_mine"
            return "/game", "exact_game"
        if host == "search.bilibili.com":
            kw = (qs.get("keyword") or qs.get("q") or [""])[0]
            return (f"/search?keyword={quote(kw)}" if kw else "/search"), "exact_search"
        if host == "live.bilibili.com":
            return "/live", "exact_live"
        if host in ("show.bilibili.com", "mall.bilibili.com"):
            return "/mall", "exact_mall"
        if host == "t.bilibili.com":
            return "/dynamic", "exact_dynamic"
        if host == "space.bilibili.com":
            return "/space/354672109", "mapped_space"
        if host == "member.bilibili.com":
            return "/creator", "exact_creator"
        if host == "message.bilibili.com":
            return "/message", "exact_message"
        if host == "account.bilibili.com":
            if "/coin" in low_path:
                return "/account/coin", "exact_coin"
            if "/setting" in low_path:
                return "/account/setting", "exact_account_setting"
            if "/realname" in low_path:
                return "/account/realname", "exact_account_realname"
            if "/answer" in low_path:
                return "/account/answer", "exact_account_answer"
            if "/official" in low_path:
                return "/account/official", "exact_account_official"
            if "/account/home" in low_path or "/site/home" in low_path:
                return "/account/home", "exact_account_home"
            return "/vip", "exact_vip"
        if host == "pay.bilibili.com":
            return "/pay", "exact_pay"
        if host == "music.bilibili.com":
            return "/music", "exact_music"
        if host == "app.bilibili.com":
            return "/app", "exact_app"
        if host == "love.bilibili.com":
            return "/love", "exact_love"
        if host == "h.bilibili.com":
            return "/h", "exact_album"
        if host == "link.bilibili.com":
            return "/link", "exact_link"
        if host == "passport.bilibili.com":
            return "/passport", "exact_passport"
        return None, "missing_route"

    is_feishu = (site_id == "feishu") or host.endswith(".feishu.cn") or host == "feishu.cn" or host.endswith(".larksuite.com")
    if is_feishu:
        if low_path.startswith("/minutes/me"):
            return "/minutes/me", "exact_minutes_me"
        if low_path.startswith("/minutes/shared"):
            return "/minutes/shared", "exact_minutes_shared"
        if low_path.startswith("/minutes/trash"):
            return "/minutes/trash", "exact_minutes_trash"
        if low_path in ("/minutes", "/minutes/home"):
            return "/minutes/home", "exact_minutes_home"
        if low_path.startswith("/minutes/"):
            return "/minutes/min_starlab_guide", "exact_minutes_detail"
        if low_path.startswith("/okr"):
            return "/okr", "exact_okr"
        if low_path.startswith("/docx/"):
            return "/docx/doc_starlab_arch", "exact_docx"
        if low_path.startswith("/drive/me"):
            return "/drive/me", "exact_drive_me"
        if low_path.startswith("/drive/shared"):
            return "/drive/shared", "exact_drive_shared"
        if low_path.startswith("/drive/favorites"):
            return "/drive/favorites", "exact_drive_fav"
        if low_path.startswith("/drive/trash"):
            return "/drive/trash", "exact_drive_trash"
        if "/drive" in low_path or "/docs" in low_path:
            return "/docs", "exact_docs"
        if low_path.startswith("/wiki/spaces"):
            return "/wiki/spaces", "exact_wiki_spaces"
        if "/wiki/" in low_path:
            return "/wiki/starlab_node", "exact_wiki_node"
        if "/wiki" in low_path:
            return "/wiki", "exact_wiki"
        if "/base" in low_path:
            return "/base", "exact_base"
        if low_path.startswith("/calendar/settings"):
            return "/calendar/settings", "exact_calendar_settings"
        if low_path.startswith("/calendar/month"):
            return "/calendar/month", "exact_calendar_month"
        if "/calendar" in low_path:
            return "/calendar", "exact_calendar"
        if "/workplace" in low_path:
            return "/workplace", "exact_workplace"
        if "/contacts" in low_path:
            return "/contacts", "exact_contacts"
        if "/task" in low_path:
            return "/tasks", "exact_tasks"
        if "/mail" in low_path:
            return "/mail", "exact_mail"
        if "/meeting" in low_path or "/vc" in low_path:
            return "/meetings", "exact_meetings"
        if "/approval" in low_path:
            return "/approvals", "exact_approvals"
        return "/", "exact_messenger"

    is_ctrip = (site_id == "ctrip") or host == "ctrip.com" or host.endswith(".ctrip.com")
    if not is_ctrip:
        try:
            canon = canonical_local_route(real_url, seed_url=real_origin)
            return canon or "/", ("exact_home" if (canon or "/") == "/" else "generic_canonical")
        except Exception:
            return path or "/", "generic_path"

    # Exact & channel-aware mappings for Ctrip
    if host in ("www.ctrip.com", "ctrip.com") and low_path in ("/", "/index.html"):
        return "/", "exact_home"
    if host == "hotels.ctrip.com":
        if low_path.startswith("/international/country"):
            cid = re.sub(r"\D+", "", low_path.split("/international/country", 1)[1]) or "4"
            return f"/hotels/international/country/{cid}", "exact_intl_country"
        if low_path.startswith("/international/landmarks"):
            return "/hotels/international/landmarks", "exact_intl_landmarks"
        m_intl_city = re.match(r"^/international/([a-z0-9_-]+)$", low_path)
        if m_intl_city and m_intl_city.group(1) not in ("", "index"):
            return f"/hotels/international/{m_intl_city.group(1)}", "exact_intl_city"
        if low_path in ("/", "/hotels", "/hotels/homepage") or low_path.startswith("/international"):
            return "/hotels", "channel_home"
        if low_path.startswith("/hotels/list") or low_path.startswith("/hotel/shanghai") or low_path.startswith("/hotel/beijing"):
            city_id = (qs.get("city") or [""])[0]
            city_map = {"2": "上海", "1": "北京", "17": "杭州", "28": "成都", "43": "三亚", "10": "西安", "25": "厦门", "32": "广州"}
            city = city_map.get(city_id, "上海")
            return f"/hotels/results?destination={quote(city)}", "mapped_list"
        if low_path.startswith("/hotels/detail") or re.match(r"^/hotel/\d+", low_path):
            return "/hotels/6245432", "mapped_detail"
        if low_path.startswith("/jiudian"):
            return "/hotels/jiudian", "exact_dir"
        return None, "missing_route"
    if host == "flights.ctrip.com":
        if low_path in ("/", "/online/channel/domestic"):
            return "/flights", "channel_home"
        if "actualtime" in low_path:
            return "/flights/actualtime/search", "exact_actualtime"
        if "fuzzysearch" in low_path or "deals" in low_path:
            return "/flights?tab=deals", "mapped_deals"
        if "airport" in low_path:
            return "/flights/airports", "mapped_airports"
        if "/online/list/" in low_path or "/booking/" in low_path:
            return "/flights/results?origin=%E4%B8%8A%E6%B5%B7&destination=%E5%8C%97%E4%BA%AC&date=2026-11-04&trip=oneway", "mapped_list"
        return None, "missing_route"
    if host == "trains.ctrip.com":
        if "overseas" in low_path:
            return "/trains?region=intl", "mapped_intl"
        if low_path in ("/", "/trainbooking", "/webapp/train"):
            return "/trains", "channel_home"
        return "/trains/results?origin=%E4%B8%8A%E6%B5%B7&destination=%E5%8C%97%E4%BA%AC&date=2026-11-04&trip=oneway", "mapped_list"
    if host == "vacations.ctrip.com":
        if low_path == "/":
            return "/vacations", "channel_home"
        if low_path.startswith("/grouptravel"):
            return "/vacations/grouptravel", "exact_group"
        if low_path.startswith("/visa"):
            return "/vacations/visa", "exact_visa"
        if low_path.startswith("/youxue"):
            return "/vacations/results?category=study", "mapped_study"
        if low_path.startswith("/privategroup"):
            return "/vacations/privategroup", "exact_private"
        if low_path.startswith("/freetravel") or low_path.startswith("/idiytour"):
            return "/vacations/freetravel", "exact_free"
        if "/travel/detail/" in low_path or "/tour/detail/" in low_path:
            return "/vacations/detail/p3541461", "mapped_detail"
        if low_path.startswith("/tour/im/"):
            return "/servicechat", "mapped_servicechat"
        if low_path.startswith("/list/") or low_path.startswith("/whole"):
            return "/vacations/results", "mapped_list"
        return None, "missing_route"
    if host == "cruise.ctrip.com":
        if "/search" in low_path or low_path.startswith("/company"):
            return "/cruise/search", "exact_cruise_search"
        return "/cruise", "exact_cruise"
    if host in ("piao.ctrip.com", "huodong.ctrip.com"):
        if low_path in ("/", "/things-to-do/web-home") or low_path.startswith("/things-to-do/list"):
            return "/attractions", "channel_home"
        if "ticket" in low_path or "detail" in low_path:
            return "/attractions/ticket/tk_sh_disney", "mapped_detail"
        return None, "missing_route"
    if host == "bus.ctrip.com":
        return "/buses", "channel_home"
    if host == "ship.ctrip.com":
        return "/ferries", "channel_home"
    if host == "car.ctrip.com":
        if "airport-transfers" in low_path:
            return "/cars/transfers", "mapped_sub"
        if "chartered" in low_path:
            return "/cars/charter", "mapped_sub"
        return "/cars/rental", "channel_home"
    if host == "you.ctrip.com":
        if low_path in ("/", "/place"):
            return "/guides/community", "channel_home"
        if re.match(r"^/asks/[^/]+/\d+", low_path) or low_path.startswith("/asks/detail"):
            return "/you/asks/shanghai-disney-early-entry", "mapped_ask_detail"
        if low_path.startswith("/asks"):
            return "/you/asks", "exact_asks"
        if re.match(r"^/travels/[^/]+/\d+", low_path) or re.match(r"^/travels/\d+", low_path):
            return "/you/travels/shanghai-disney-bund-3days", "mapped_travel_detail"
        if low_path.startswith("/travels"):
            return "/you/travels", "exact_travels"
        if low_path.startswith("/members"):
            return "/you/members", "exact_members"
        if low_path.startswith("/dianping"):
            return "/you/dianping", "exact_dianping"
        if "sight/" in low_path:
            return "/attractions/shanghai/disneyland", "mapped_sight"
        if "beijing" in low_path:
            return "/guides/beijing", "exact_beijing"
        if "shanghai" in low_path or low_path.startswith("/place/"):
            return "/guides/shanghai", "exact_shanghai"
        return None, "missing_route"
    if host == "lipin.ctrip.com":
        if "intentional" in low_path:
            return "/gifts/enterprise", "exact_enterprise"
        if low_path.startswith("/xcb"):
            return "/gifts/xcb", "exact_xcb"
        if "wechat" in low_path:
            return "/gifts/wechat", "exact_wechat"
        if low_path.startswith("/notice/detail/"):
            nid = low_path.split("/notice/detail/", 1)[1].strip("/") or "281"
            return f"/gifts/notice/{nid}", "exact_notice"
        if low_path.startswith("/physical/"):
            cid = low_path.split("/physical/", 1)[1].strip("/") or "471"
            return f"/gifts/physical/{cid}", "exact_physical"
        return "/gifts", "channel_home"
    if host == "ct.ctrip.com":
        if low_path in ("/", "/index.html"):
            return "/corporate", "channel_home"
        return None, "b2b_subpage"
    if host in ("g.ctrip.com", "mall.ctrip.com"):
        return "/global-shop", "exact_global_shop"
    if host == "my.ctrip.com":
        if "home" in low_path and "passenger" not in low_path and "address" not in low_path and "invoice" not in low_path:
            return "/my/home", "exact_my_home"
        if "/myinfo/hotel" in low_path:
            return "/orders?type=hotel", "exact_hotel_orders"
        if "orderdetail" in low_path or "/myorder/detail" in low_path:
            return "/orders/CT260001", "mapped_order_detail"
        if "myorder" in low_path:
            return "/orders", "exact_orders"
        if "favorite" in low_path:
            return "/my/favorites", "exact_fav"
        if "passenger" in low_path:
            return "/my/passengers", "exact_pax"
        if "address" in low_path:
            return "/my/address", "exact_addr"
        if "invoice" in low_path:
            return "/my/invoice", "exact_inv"
        return None, "missing_route"
    if host == "messagelist.ctrip.com":
        return "/my/messages", "exact_msg"
    if host == "smarket.ctrip.com":
        return "/my/coupons", "exact_coupons"
    if host == "sinfo.ctrip.com":
        if "mileage" in low_path:
            return "/my/points", "exact_points"
        if "userinfo" in low_path:
            return "/my/profile", "exact_profile"
        return None, "missing_route"
    if host == "secure.ctrip.com":
        if "cash" in low_path:
            return "/my/wallet/cash", "exact_wallet_cash"
        if "safety" in low_path:
            return "/my/wallet/safety", "exact_wallet_safety"
        return "/my/wallet", "exact_wallet"
    if host == "help.ctrip.com":
        return "/help", "exact_help"
    if host == "kefu.ctrip.com":
        return "/customer-service", "exact_kefu"
    if host == "servicechat.ctrip.com":
        return "/servicechat", "exact_servicechat"
    if host == "forex.ctrip.com":
        return "/forex", "exact_forex"
    if host == "jr.ctrip.com":
        return "/finance", "exact_finance"
    if host == "my.ctrip.com" and "/myinfo/hotel" in low_path:
        return "/orders?type=hotel", "exact_hotel_orders"
    if host == "passport.ctrip.com" and "fastorder" in low_path:
        return "/passport/fast-order", "exact_fastorder"
    return None, "missing_route"


def _same_brand_domain(url: str, real_origin: str) -> bool:
    h = (urlparse(url).hostname or "").lower()
    root_h = (urlparse(real_origin).hostname or "").lower()
    parts = root_h.split(".")
    base = ".".join(parts[-2:]) if len(parts) >= 2 else root_h
    if not h or not base:
        return False
    if h != base and not h.endswith("." + base):
        return False
    # Exclude pure CDN/static/ad/login hosts from exploration
    if any(h.startswith(pre) for pre in ("pages.", "dimg", "pic.", "webresource.", "ws-s.", "passport.", "accounts.", "m.")):
        return False
    return True


def _compute_widget_parity(real_t: dict[str, Any], local_t: dict[str, Any]) -> dict[str, Any]:
    rc = real_t.get("counts") or {}
    lc = local_t.get("counts") or {}
    dims = ("headings", "tabs", "buttons", "inputs", "filters", "forms")
    ratios: dict[str, float] = {}
    for d in dims:
        rv = int(rc.get(d) or 0)
        lv = int(lc.get(d) or 0)
        if rv == 0:
            ratios[d] = 1.0
        else:
            ratios[d] = round(min(1.0, lv / max(1, rv)), 3)
    overall = round(sum(ratios.values()) / max(1, len(ratios)), 3)

    # Identify concrete real tabs / filters / headings missing from local text
    local_blob = (local_t.get("body_text") or "").lower()
    missing_tabs = [t for t in (real_t.get("tabs") or []) if len(t) >= 2 and t.lower() not in local_blob][:12]
    missing_filters = [f for f in (real_t.get("filters") or []) if len(f) >= 2 and f.lower() not in local_blob][:12]
    missing_headings = [h for h in (real_t.get("headings") or []) if len(h) >= 2 and h.lower() not in local_blob][:10]

    rh = max(1, int(real_t.get("scroll_height") or 900))
    lh = int(local_t.get("scroll_height") or 0)
    height_ratio = round(lh / rh, 3)

    return {
        "overall_score": overall,
        "dimension_ratios": ratios,
        "real_counts": rc,
        "local_counts": lc,
        "height_ratio": height_ratio,
        "real_height": rh,
        "local_height": lh,
        "missing_tabs": missing_tabs,
        "missing_filters": missing_filters,
        "missing_headings": missing_headings,
    }


def _is_known_pc_qr_boundary_url(url: str, *, site_id: str | None = None) -> bool:
    return is_known_qr_boundary_url(url, site_id=site_id)


def _detect_real_capture_quality(
    real_url: str,
    real_t: dict[str, Any],
    local_t: dict[str, Any],
    *,
    site_id: str | None = None,
    allow_headless_degraded: bool = True,
) -> tuple[bool, bool, str]:
    """Detect (is_qr_upgraded, is_headless_degraded, note) via shared `webanything.capture_quality`."""
    return evaluate_pair_capture_quality(
        real_url,
        real_t,
        local_t,
        site_id=site_id,
        allow_headless_degraded=allow_headless_degraded,
    )


NON_C_END_B2B_HOSTS = (
    "sec.ctrip.com",
    "u.ctrip.com",
    "zc.ctrip.com",
    "careers.ctrip.com",
    "ebooking.ctrip.com",
    "dst.ctrip.com",
    "rulecenter.ctrip.com",
    "cm.bilibili.com",
    "e.bilibili.com",
    "cc.bilibili.com",
    "ir.bilibili.com",
    "jobs.bilibili.com",
    "app.bilibili.com",
    "pay.bilibili.com",
    "open.feishu.cn",
    "accounts.feishu.cn",
    "passport.feishu.cn",
)


def _is_b2b_out_of_scope_url(url: str) -> bool:
    if not url:
        return False
    p = urlparse(url)
    h = (p.hostname or "").lower()
    path = (p.path or "/").rstrip("/").lower() or "/"
    if any(h == bh or h.endswith("." + bh) for bh in NON_C_END_B2B_HOSTS):
        return True
    if h == "ct.ctrip.com" and path not in ("/", "/index.html"):
        return True
    if h == "hotels.ctrip.com" and (path.startswith("/commerce") or path.startswith("/list-your-property")):
        return True
    if h == "you.ctrip.com" and path.startswith("/intelligence"):
        return True
    if h == "we.ctrip.com":
        return True
    if h in ("www.bilibili.com", "bilibili.com") and any(
        path.startswith(pre)
        for pre in (
            "/blackboard/privacy",
            "/blackboard/help",
            "/blackboard/activity-",
            "/blackboard/aboutus",
            "/blackboard/contact",
            "/blackboard/join",
            "/protocal",
            "/client",
            "/correspond",
        )
    ):
        return True
    if h == "game.bilibili.com" and (path.startswith("/jiazhang") or path.startswith("/kf")):
        return True
    if h == "account.bilibili.com" and path.startswith("/resetpwd"):
        return True
    if h == "www.feishu.cn" and any(
        path == pre or path.startswith(pre + "/")
        for pre in (
            "/hc",
            "/product",
            "/customers",
            "/pricing",
            "/download",
            "/about",
            "/security",
            "/service",
            "/privacy",
            "/contact",
            "/community",
            "/blog",
            "/content",
            "/solutions",
            "/events",
            "/partners",
            "/jobs",
            "/legal",
            "/trust",
            "/ssl",
        )
    ):
        return True
    return False


def _classify_item(item: dict[str, Any]) -> str:
    if item.get("b2b_out_of_scope"):
        return "b2b_out_of_scope"
    if item.get("auth_blocked"):
        return "auth_required"
    if not item.get("local_path"):
        return "missing_route"
    if item.get("qr_boundary_upgraded"):
        return "upgraded_from_qr"
    if item.get("headless_degraded"):
        return "headless_degraded"
    ssim = item.get("viewport_ssim")
    pix = item.get("pixel_similarity")
    wp = (item.get("widget_parity") or {}).get("overall_score")
    if ssim is None:
        return "pending"
    if ssim >= 0.72 and (wp is None or wp >= 0.65):
        return "aligned"
    # Multi-signal layout alignment: dynamic hero/card photography can lower raw patch SSIM even when
    # overall page layout, palette, and controls are 80%+ aligned (avoid false "major_gap" alerts).
    if (
        isinstance(pix, (int, float))
        and pix >= 0.80
        and isinstance(wp, (int, float))
        and wp >= 0.72
        and ssim >= 0.22
    ):
        return "needs_polish"
    if ssim < 0.45 or (wp is not None and wp < 0.40):
        return "major_gap"
    return "needs_polish"


class DiffWorkbenchState:
    def __init__(
        self,
        *,
        site_id: str,
        local_url: str,
        real_origin: str,
        storage_state: Path,
        evidence_dir: Path | None,
        work_dir: Path,
    ) -> None:
        self.site_id = site_id
        self.local_url = local_url.rstrip("/")
        self.real_origin = real_origin.rstrip("/")
        self.storage_state = storage_state
        self.evidence_dir = evidence_dir
        self.work_dir = work_dir
        self.shots_dir = work_dir / "shots"
        self.shots_dir.mkdir(parents=True, exist_ok=True)
        self.state_file = work_dir / "comparison_state.json"

        self.lock = threading.Lock()
        self.items: dict[str, dict[str, Any]] = {}
        self.frontier: list[dict[str, Any]] = []
        self.explorer_running = False
        self.explorer_stop = threading.Event()
        self.explorer_log: list[str] = []
        self.auth_status: dict[str, Any] = {
            "authenticated": False,
            "checked_at": "",
            "note": "未检测（点击「真站登录 / 检测登录态」）",
        }
        self.login_window_open = False
        self.visible_snap_open = False
        self.visible_snap_url = ""
        self._vsnap_cmd_q: queue.Queue[dict[str, Any]] = queue.Queue()
        self._vsnap_thread: threading.Thread | None = None
        self._cached_evidence_index: list[dict[str, Any]] = []

        self._build_cached_evidence_index()
        self._load_or_seed()

    def _build_cached_evidence_index(self) -> None:
        self._cached_evidence_index = []
        if not self.evidence_dir:
            return
        routes_dir = self.evidence_dir / "authorized-browser-export" / "routes"
        if not routes_dir.is_dir():
            return
        for rjson in sorted(routes_dir.glob("*.json")):
            if any(
                rjson.name.endswith(s)
                for s in (".assets.json", ".svgs.json", ".xhr.json", ".xhr-summary.json", ".styles.json", ".in-page.json")
            ):
                continue
            try:
                snap = json.loads(rjson.read_text(encoding="utf-8"))
            except Exception:
                continue
            src_url = str(snap.get("source_url") or snap.get("url") or "")
            if not src_url or is_low_value_seo_url(src_url):
                continue
            vis_png = routes_dir / f"{rjson.stem}.source-visible.png"
            full_png = routes_dir / f"{rjson.stem}.source-full.png"
            if not vis_png.is_file():
                continue
            action_count = int(snap.get("action_count") or 0)
            auth_redir = bool(snap.get("auth_redirect_detected"))
            local_path, _ = map_real_url_to_local_path(src_url, self.real_origin, site_id=self.site_id)
            if not local_path and snap.get("canonical_local_route"):
                local_path = str(snap["canonical_local_route"])
            self._cached_evidence_index.append(
                {
                    "stem": rjson.stem,
                    "title": str(snap.get("title") or rjson.stem).strip()[:28],
                    "src_url": src_url,
                    "local_path": local_path,
                    "vis_png": vis_png,
                    "full_png": full_png if full_png.is_file() else None,
                    "is_rich": (action_count >= 8 and not auth_redir),
                    "action_count": action_count,
                }
            )

    def _find_cached_evidence(self, real_url: str, local_path: str | None) -> tuple[Path | None, Path | None]:
        norm_u = real_url.rstrip("/")
        for entry in self._cached_evidence_index:
            if not entry.get("is_rich"):
                continue
            if entry["src_url"].rstrip("/") == norm_u or (local_path and entry.get("local_path") == local_path):
                return entry["vis_png"], entry["full_png"]
        return None, None

    def _reclassify_loaded_item(self, it: dict[str, Any]) -> None:
        real_url = str(it.get("real_url") or "")
        if real_url:
            if _is_b2b_out_of_scope_url(real_url):
                it["b2b_out_of_scope"] = True
                it["quality_note"] = "非C端/B2B营销或内部合作后台页面（已从C端对比均值中隔离，保留记录便于查阅）"
                it["status"] = _classify_item(it)
                return
            mapped, _ = map_real_url_to_local_path(real_url, self.real_origin, site_id=self.site_id)
            if mapped and mapped != it.get("local_path"):
                it["local_path"] = mapped
                # Newly mapped/specialized route needs a fresh comparison against the new local template
                it["viewport_ssim"] = None
                it["below_fold_ssim"] = None
                it["status"] = "pending"

        source_mode = str(it.get("source_mode") or "")
        # Never downgrade an explicit visible-browser real capture
        if source_mode == "visible_browser_snap":
            it["headless_degraded"] = False
            it["status"] = _classify_item(it)
            return

        if it.get("local_path") and _is_known_pc_qr_boundary_url(real_url, site_id=self.site_id):
            it["qr_boundary_upgraded"] = True
            it["headless_degraded"] = False
            it["source_mode"] = "pc_qr_boundary"
            it["quality_note"] = "真站 PC 端仅提供扫码跳转 App 的边界页，本地已升级为完整可订交易页（不计入 PC SSIM 惩罚，视觉基准请参考手机端 App）"
        elif (
            source_mode in ("live_real", "headless_degraded")
            and not it.get("auth_blocked")
            and not it.get("qr_boundary_upgraded")
        ):
            wp = it.get("widget_parity") or {}
            rc = wp.get("real_counts") or {}
            f1 = it.get("text_f1")
            if rc and (
                (int(rc.get("visible_links") or 0) < 3 and int(rc.get("buttons") or 0) < 3 and int(rc.get("headings") or 0) < 2)
                or (f1 == 0.0 and int(rc.get("headings") or 0) == 0)
            ):
                it["headless_degraded"] = True
                it["source_mode"] = "headless_degraded"
                it["quality_note"] = "真站在无头浏览器下返回空壳/受限页，已从均值惩罚中剔除；请点击「📸 打开可见窗」正常加载后再点「📸 抓拍可见窗对比」"

        it["status"] = _classify_item(it)

    def _log(self, msg: str) -> None:
        line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
        with self.lock:
            self.explorer_log.append(line)
            if len(self.explorer_log) > 200:
                self.explorer_log = self.explorer_log[-200:]

    def _save(self) -> None:
        payload = {
            "site_id": self.site_id,
            "local_url": self.local_url,
            "real_origin": self.real_origin,
            "updated_at": _now_iso(),
            "auth_status": self.auth_status,
            "items": list(self.items.values()),
            "frontier_count": len(self.frontier),
            "frontier_sample": self.frontier[:40],
        }
        self.state_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _load_or_seed(self) -> None:
        if self.state_file.is_file():
            try:
                data = json.loads(self.state_file.read_text(encoding="utf-8"))
                for it in data.get("items") or []:
                    if isinstance(it, dict) and it.get("id"):
                        self.items[it["id"]] = it
                if isinstance(data.get("auth_status"), dict):
                    self.auth_status = data["auth_status"]
                if isinstance(data.get("frontier_sample"), list):
                    self.frontier = [x for x in data["frontier_sample"] if isinstance(x, dict) and x.get("real_url")]
            except Exception:
                pass

        # Seed curated channel pairs for known sites, or auto-seed from real_origin + evidence_dir
        if self.site_id == "ctrip":
            seed_pairs = CTRIP_SEED_PAIRS
        elif self.site_id == "bilibili":
            seed_pairs = BILIBILI_SEED_PAIRS
        elif self.site_id == "feishu":
            seed_pairs = FEISHU_SEED_PAIRS
        else:
            seed_pairs = [
                {
                    "id": "home",
                    "label": f"{self.site_id} 首页",
                    "channel": "首页",
                    "depth": 0,
                    "local_path": "/",
                    "real_url": self.real_origin + "/",
                }
            ]
            seen_seed_urls = {self.real_origin + "/", self.real_origin}
            for entry in self._cached_evidence_index:
                su = entry["src_url"]
                if su in seen_seed_urls:
                    continue
                seen_seed_urls.add(su)
                lp = entry.get("local_path") or "/"
                seed_pairs.append(
                    {
                        "id": entry.get("stem") or _slug_for_url(su),
                        "label": entry.get("title") or lp,
                        "channel": (lp.strip("/").split("/")[0] if lp.strip("/") else "首页"),
                        "depth": 0 if lp == "/" else 1,
                        "local_path": lp,
                        "real_url": su,
                    }
                )

        for seed in seed_pairs:
            if seed["id"] not in self.items:
                self.items[seed["id"]] = {
                    **seed,
                    "status": "pending",
                    "auth_blocked": False,
                    "viewport_ssim": None,
                    "below_fold_ssim": None,
                    "pixel_similarity": None,
                    "text_f1": None,
                    "widget_parity": None,
                    "top_diff_zones": [],
                    "left_png": "",
                    "right_png": "",
                    "diff_png": "",
                    "left_full_png": "",
                    "right_full_png": "",
                    "discovered_links_count": 0,
                    "discovered_from": "seed",
                    "captured_at": "",
                    "source_mode": "pending",
                }

        # Hydrate cached authenticated screenshots from --evidence-dir so user immediately sees real captures
        for entry in self._cached_evidence_index:
            src_url = entry["src_url"]
            local_path = entry["local_path"]
            vis_png = entry["vis_png"]
            full_png = entry["full_png"]
            matched_id = None
            for iid, it in self.items.items():
                if (local_path and it.get("local_path") == local_path) or it.get("real_url") == src_url:
                    matched_id = iid
                    break
            if matched_id and not self.items[matched_id].get("right_png"):
                self.items[matched_id]["right_png"] = str(vis_png)
                if full_png and full_png.is_file():
                    self.items[matched_id]["right_full_png"] = str(full_png)
                self.items[matched_id]["source_mode"] = "cached_auth_evidence"

        # Re-classify existing items so QR-boundary upgrades and headless-degraded shells are cleanly separated
        for it in self.items.values():
            self._reclassify_loaded_item(it)
        self._save()

    def check_auth_state(self) -> dict[str, Any]:
        from playwright.sync_api import sync_playwright

        has_state = self.storage_state.is_file()
        try:
            with sync_playwright() as p:
                b = p.chromium.launch(headless=True)
                ctx_kw: dict[str, Any] = {"viewport": {"width": 1440, "height": 900}, "locale": "zh-CN"}
                if has_state:
                    ctx_kw["storage_state"] = str(self.storage_state)
                ctx = b.new_context(**ctx_kw)
                page = ctx.new_page()
                if self.site_id == "ctrip":
                    auth_probe_url = "https://my.ctrip.com/myinfo/home"
                elif self.site_id == "bilibili":
                    auth_probe_url = "https://account.bilibili.com/account/home"
                elif self.site_id == "feishu":
                    auth_probe_url = f"{self.real_origin}/next/messenger/"
                else:
                    auth_probe_url = self.real_origin + "/"
                page.goto(auth_probe_url, wait_until="domcontentloaded", timeout=20000)
                page.wait_for_timeout(2000)
                final_url = page.url
                host_l = (urlparse(final_url).hostname or "").lower()
                path_l = (urlparse(final_url).path or "").lower()
                ok = not bool(AUTH_WALL_HOST_RE.search(host_l)) and "/login" not in path_l and "/accounts/page/login" not in path_l
                if self.site_id == "bilibili":
                    ck_names = {c.get("name") for c in ctx.cookies()}
                    ok = ok and bool({"SESSDATA", "DedeUserID"} & ck_names)
                elif self.site_id == "feishu":
                    ok = ok and ("feishu.cn" in host_l or "larksuite.com" in host_l) and any(
                        seg in path_l for seg in ("/next/", "/drive", "/calendar", "/mail", "/wiki", "/base")
                    )
                b.close()
            self.auth_status = {
                "authenticated": ok,
                "checked_at": _now_iso(),
                "note": f"真站已登录（{self.site_id}，可深度抓取需登录页面）" if ok else f"真站未登录或登录态已过期（请点击「真站登录」扫码登录 {self.site_id}）",
            }
        except Exception as exc:
            self.auth_status = {
                "authenticated": False,
                "checked_at": _now_iso(),
                "note": f"登录态检测异常：{exc}",
            }
        self._save()
        return self.auth_status

    def open_login_window_async(self) -> bool:
        if self.login_window_open:
            return False

        def _worker() -> None:
            from playwright.sync_api import sync_playwright

            self.login_window_open = True
            self._log(f"已弹出可见真站 Chromium 登录窗口，请在窗口内完成 {self.site_id} 登录（最长等待 3 分钟）…")
            try:
                with sync_playwright() as p:
                    b = p.chromium.launch(headless=False)
                    ctx_kw: dict[str, Any] = {"viewport": {"width": 1280, "height": 860}, "locale": "zh-CN"}
                    if self.storage_state.is_file():
                        ctx_kw["storage_state"] = str(self.storage_state)
                    ctx = b.new_context(**ctx_kw)
                    page = ctx.new_page()
                    if self.site_id == "ctrip":
                        login_url = "https://passport.ctrip.com/user/login?backurl=https%3A%2F%2Fmy.ctrip.com%2Fmyinfo%2Fhome"
                    elif self.site_id == "bilibili":
                        login_url = "https://passport.bilibili.com/login"
                    elif self.site_id == "feishu":
                        login_url = "https://www.feishu.cn/next/messenger/"
                    else:
                        login_url = self.real_origin + "/"
                    page.goto(login_url, wait_until="domcontentloaded", timeout=30000)
                    deadline = time.time() + 180
                    logged_in = False
                    detected_tenant_origin = ""
                    watch_cookie_names = {
                        "ctrip": ("cticket", "ticket_ctrip", "AHeadUserInfo", "UBT_VID"),
                        "bilibili": ("SESSDATA", "DedeUserID", "bili_jct"),
                        "feishu": ("session", "passport_web_did", "lark_oapi_csrf_token", "session_list"),
                    }.get(self.site_id, ("session", "token", "sid", "auth"))
                    init_cookies = {
                        c["name"]: c.get("value", "")
                        for c in ctx.cookies()
                        if c.get("name") in watch_cookie_names
                    }
                    while time.time() < deadline:
                        try:
                            # MUST use wait_for_timeout (NOT time.sleep) so Playwright sync event loop pumps navigation/cookie events!
                            page.wait_for_timeout(1000)
                        except Exception:
                            break
                        try:
                            urls = [pg.url for pg in ctx.pages if not pg.is_closed()]
                            if not urls:
                                break
                            nav_ok = False
                            for u in urls:
                                up = urlparse(u)
                                host = (up.hostname or "").lower()
                                path_l = (up.path or "").lower()
                                if self.site_id == "ctrip":
                                    if host and "ctrip.com" in host and not AUTH_WALL_HOST_RE.search(host) and "/login" not in path_l:
                                        nav_ok = True
                                        break
                                elif self.site_id == "bilibili":
                                    if host in ("www.bilibili.com", "space.bilibili.com", "account.bilibili.com") and "/login" not in path_l:
                                        nav_ok = True
                                        break
                                elif self.site_id == "feishu":
                                    if (host.endswith(".feishu.cn") or host.endswith(".larksuite.com")) and not AUTH_WALL_HOST_RE.search(host) and "/accounts/" not in path_l and "/login" not in path_l:
                                        if any(seg in path_l for seg in ("/next/", "/drive", "/calendar", "/mail", "/wiki", "/base")):
                                            detected_tenant_origin = f"{up.scheme or 'https'}://{host}"
                                            nav_ok = True
                                            break
                                else:
                                    if host and not AUTH_WALL_HOST_RE.search(host) and "/login" not in path_l:
                                        nav_ok = True
                                        break
                            cur_cookies = {
                                c["name"]: c.get("value", "")
                                for c in ctx.cookies()
                                if c.get("name") in watch_cookie_names
                            }
                            if self.site_id == "ctrip":
                                cookie_ok = bool(
                                    (cur_cookies.get("cticket") and cur_cookies.get("cticket") != init_cookies.get("cticket"))
                                    or (cur_cookies.get("ticket_ctrip") and cur_cookies.get("ticket_ctrip") != init_cookies.get("ticket_ctrip"))
                                    or ("IsLogin=T" in cur_cookies.get("AHeadUserInfo", "") and cur_cookies.get("AHeadUserInfo") != init_cookies.get("AHeadUserInfo"))
                                )
                            elif self.site_id == "bilibili":
                                cookie_ok = bool(cur_cookies.get("SESSDATA") and cur_cookies.get("DedeUserID"))
                            elif self.site_id == "feishu":
                                cookie_ok = False  # Wait until redirect reaches the user's authenticated Feishu tenant URL
                            else:
                                cookie_ok = any(cur_cookies.get(k) and cur_cookies.get(k) != init_cookies.get(k) for k in watch_cookie_names)
                            if nav_ok or cookie_ok:
                                try:
                                    page.wait_for_timeout(1800)
                                except Exception:
                                    pass
                                self.storage_state.parent.mkdir(parents=True, exist_ok=True)
                                ctx.storage_state(path=str(self.storage_state))
                                logged_in = True
                                break
                        except Exception:
                            break
                    try:
                        b.close()
                    except Exception:
                        pass
                if logged_in:
                    # For Feishu, rewrite seed URLs from generic www.feishu.cn to the user's real authenticated tenant origin!
                    if self.site_id == "feishu" and detected_tenant_origin:
                        with self.lock:
                            self.real_origin = detected_tenant_origin
                            for it in self.items.values():
                                ru = str(it.get("real_url") or "")
                                if ru.startswith("https://www.feishu.cn"):
                                    it["real_url"] = ru.replace("https://www.feishu.cn", detected_tenant_origin, 1)
                        self._log(f"已自动识别飞书真实租户域名：{detected_tenant_origin}")
                    self.auth_status = {
                        "authenticated": True,
                        "checked_at": _now_iso(),
                        "note": f"✅ 真站账号登录成功并已持久化 storage_state（{self.real_origin}），可随时启动深度对比！",
                    }
                    self._log("真站登录成功，已保存最新登录态！")
                else:
                    self._log("登录窗口已关闭或超时，未检测到新登录态。")
            except Exception as exc:
                self._log(f"登录窗口异常：{exc}")
            finally:
                self.login_window_open = False
                self._save()

        threading.Thread(target=_worker, daemon=True).start()
        return True

    def open_visible_snap_window(self, real_url: str) -> dict[str, Any]:
        """Open (or navigate) a user-visible normal Chromium window for live snapshot comparison."""
        target = real_url or self.real_origin
        if self._vsnap_thread and self._vsnap_thread.is_alive() and self.visible_snap_open:
            evt = threading.Event()
            res: dict[str, Any] = {}
            self._vsnap_cmd_q.put({"op": "goto", "url": target, "event": evt, "result": res})
            evt.wait(timeout=20)
            self._log(f"📸 可见真站窗已导航至：{target}")
            return {"opened": True, "reused": True, "url": res.get("url") or target, "ok": res.get("ok", True)}

        # Drain any leftover commands from a previous closed session
        while not self._vsnap_cmd_q.empty():
            try:
                self._vsnap_cmd_q.get_nowait()
            except queue.Empty:
                break

        def _vsnap_loop() -> None:
            from playwright.sync_api import sync_playwright

            self.visible_snap_open = True
            self.visible_snap_url = target
            self._log(f"📸 已弹出可见真站 Chromium 窗口：{target}（正常加载/登录完成后点「📸 抓拍可见窗对比」）")
            try:
                with sync_playwright() as p:
                    b = p.chromium.launch(headless=False, args=["--window-size=1460,980"])
                    ctx_kw: dict[str, Any] = {"viewport": {"width": 1440, "height": 900}, "locale": "zh-CN"}
                    if self.storage_state.is_file():
                        ctx_kw["storage_state"] = str(self.storage_state)
                    ctx = b.new_context(**ctx_kw)
                    page = ctx.new_page()
                    try:
                        page.goto(target, wait_until="domcontentloaded", timeout=30000)
                    except Exception as exc:
                        self._log(f"可见真站窗加载提示：{exc}")

                    while b.is_connected():
                        try:
                            open_pages = [pg for pg in ctx.pages if not pg.is_closed()]
                        except Exception:
                            break
                        if not open_pages:
                            break
                        active_pg = open_pages[-1]
                        try:
                            self.visible_snap_url = active_pg.url
                        except Exception:
                            pass

                        cmd = None
                        try:
                            cmd = self._vsnap_cmd_q.get_nowait()
                        except queue.Empty:
                            cmd = None

                        if cmd:
                            op = cmd.get("op")
                            evt = cmd.get("event")
                            res_box = cmd.get("result")
                            if res_box is None:
                                res_box = {}
                            try:
                                if op == "close":
                                    res_box["ok"] = True
                                    if evt:
                                        evt.set()
                                    break
                                elif op == "goto":
                                    u = cmd["url"]
                                    active_pg.goto(u, wait_until="domcontentloaded", timeout=30000)
                                    self.visible_snap_url = active_pg.url
                                    res_box["ok"] = True
                                    res_box["url"] = self.visible_snap_url
                                elif op == "capture":
                                    r_png = Path(cmd["right_png"])
                                    r_full = Path(cmd["right_full_png"])
                                    try:
                                        self.storage_state.parent.mkdir(parents=True, exist_ok=True)
                                        ctx.storage_state(path=str(self.storage_state))
                                    except Exception:
                                        pass
                                    try:
                                        active_pg.set_viewport_size({"width": 1440, "height": 900})
                                        active_pg.wait_for_timeout(250)
                                    except Exception:
                                        pass
                                    real_t = active_pg.evaluate(TELEMETRY_JS)
                                    active_pg.screenshot(path=str(r_png), full_page=False)
                                    try:
                                        sh = min(6000, max(900, int(real_t.get("scroll_height") or 900)))
                                        active_pg.screenshot(path=str(r_full), clip={"x": 0, "y": 0, "width": 1440, "height": sh})
                                    except Exception:
                                        pass
                                    res_box["ok"] = True
                                    res_box["real_t"] = real_t
                                    res_box["final_url"] = active_pg.url
                            except Exception as exc:
                                res_box["ok"] = False
                                res_box["error"] = str(exc)
                            finally:
                                if evt:
                                    evt.set()

                        try:
                            active_pg.wait_for_timeout(350)
                        except Exception:
                            break
                    try:
                        b.close()
                    except Exception:
                        pass
            except Exception as exc:
                self._log(f"可见真站窗口退出：{exc}")
            finally:
                self.visible_snap_open = False
                self.visible_snap_url = ""
                self._log("可见真站窗口已关闭。")

        self._vsnap_thread = threading.Thread(target=_vsnap_loop, daemon=True)
        self._vsnap_thread.start()
        return {"opened": True, "reused": False, "url": target}

    def close_visible_snap_window(self) -> dict[str, Any]:
        if not self.visible_snap_open:
            return {"closed": True, "was_open": False}
        evt = threading.Event()
        res: dict[str, Any] = {}
        self._vsnap_cmd_q.put({"op": "close", "event": evt, "result": res})
        evt.wait(timeout=5)
        return {"closed": True, "was_open": True}

    def capture_visible_snap(self, item_id: str) -> dict[str, Any]:
        """Snapshot the currently open visible real-browser tab and diff against our local replica."""
        if not self.visible_snap_open:
            return {"ok": False, "error": "请先点击「📸 打开可见窗」打开并加载真站页面后再抓拍对比"}
        if item_id not in self.items:
            return {"ok": False, "error": f"unknown item_id: {item_id}"}

        base = dict(self.items[item_id])
        real_url = base["real_url"]
        local_path = base.get("local_path")
        slug = _slug_for_url(real_url)
        right_png = self.shots_dir / f"{slug}.right.png"
        right_full_png = self.shots_dir / f"{slug}.right-full.png"
        left_png = self.shots_dir / f"{slug}.left.png"
        left_full_png = self.shots_dir / f"{slug}.left-full.png"
        diff_png = self.shots_dir / f"{slug}.diff.png"

        # 1) Capture live visible real tab on the visible-browser owner thread
        evt = threading.Event()
        cap_res: dict[str, Any] = {}
        self._vsnap_cmd_q.put(
            {
                "op": "capture",
                "right_png": str(right_png),
                "right_full_png": str(right_full_png),
                "event": evt,
                "result": cap_res,
            }
        )
        if not evt.wait(timeout=30) or not cap_res.get("ok"):
            err = cap_res.get("error") or "抓拍可见窗超时，请确认窗口仍在打开状态"
            self._log(f"抓拍可见窗失败 {item_id}: {err}")
            return {"ok": False, "error": err}

        real_t = cap_res.get("real_t") or {}
        final_real_url = cap_res.get("final_url") or real_url

        # 2) Capture local replica at identical 1440x900 viewport
        local_t: dict[str, Any] = {}
        if local_path:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                b = p.chromium.launch(headless=True)
                ctx_l = b.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN")
                pl = ctx_l.new_page()
                try:
                    pl.goto(self.local_url + local_path, wait_until="domcontentloaded", timeout=15000)
                    pl.wait_for_timeout(1200)
                    local_t = pl.evaluate(TELEMETRY_JS)
                    pl.screenshot(path=str(left_png), full_page=False)
                    try:
                        sh_l = min(6000, max(900, int(local_t.get("scroll_height") or 900)))
                        pl.screenshot(path=str(left_full_png), clip={"x": 0, "y": 0, "width": 1440, "height": sh_l})
                    except Exception:
                        pass
                except Exception as exc:
                    self._log(f"本地副本抓取失败 {local_path}: {exc}")
                b.close()

        # 3) Compute visual diff, below-fold SSIM, text F1, and widget parity
        viewport_ssim = None
        pixel_sim = None
        below_fold_ssim = None
        top_diff_zones: list[dict[str, Any]] = []
        text_f1 = None
        widget_parity = None

        if right_png.is_file() and left_png.is_file():
            try:
                vis = pvd.compare_screenshots(right_png, left_png, annotated_out=diff_png)
                viewport_ssim = vis.get("ssim")
                pixel_sim = vis.get("pixel_similarity")
                top_diff_zones = vis.get("top_mismatch_regions") or []
            except Exception as exc:
                self._log(f"可见窗视觉对比异常 {item_id}: {exc}")

        if right_full_png.is_file() and left_full_png.is_file():
            try:
                fp = pvd.compare_full_page_screenshots(right_full_png, left_full_png, band_height=900)
                below_fold_ssim = fp.get("below_fold_mean_ssim")
            except Exception:
                pass

        if real_t and local_t:
            try:
                f1_res = pvd.compute_text_f1(real_t.get("body_text") or "", local_t.get("body_text") or "")
                text_f1 = f1_res.get("f1")
            except Exception:
                pass
            widget_parity = _compute_widget_parity(real_t, local_t)

        qr_upgraded, _, qr_note = _detect_real_capture_quality(
            final_real_url, real_t, local_t, site_id=self.site_id, allow_headless_degraded=False
        )
        rec = {
            **base,
            "real_title": real_t.get("title") or base.get("real_title") or "",
            "local_title": local_t.get("title") or base.get("local_title") or "",
            "auth_blocked": False,
            "qr_boundary_upgraded": qr_upgraded,
            "headless_degraded": False,
            "quality_note": qr_note or f"📸 来自用户可见真实浏览器实拍（{final_real_url}）",
            "source_mode": "pc_qr_boundary" if qr_upgraded else "visible_browser_snap",
            "viewport_ssim": viewport_ssim,
            "below_fold_ssim": below_fold_ssim,
            "pixel_similarity": pixel_sim,
            "text_f1": text_f1,
            "widget_parity": widget_parity,
            "top_diff_zones": top_diff_zones[:5],
            "left_png": str(left_png) if left_png.is_file() else "",
            "right_png": str(right_png) if right_png.is_file() else "",
            "diff_png": str(diff_png) if diff_png.is_file() else "",
            "left_full_png": str(left_full_png) if left_full_png.is_file() else "",
            "right_full_png": str(right_full_png) if right_full_png.is_file() else "",
            "captured_at": _now_iso(),
        }
        rec["status"] = _classify_item(rec)
        with self.lock:
            self.items[item_id] = rec
            self._save()
        self._log(
            f"📸 可见窗实拍对比完成 {rec['label']}: status={rec['status']} ssim={viewport_ssim} "
            f"bf={below_fold_ssim} f1={text_f1} wp={(widget_parity or {}).get('overall_score')}"
        )
        return {"ok": True, "item": rec}

    def launch_paired_browsers_async(self, local_path: str = "/", real_url: str = "") -> None:
        real_target = real_url or self.real_origin
        local_target = self.local_url + (local_path if local_path.startswith("/") else "/" + local_path)

        def _worker() -> None:
            from playwright.sync_api import sync_playwright

            self._log(f"启动双真机窗口：左={local_target} | 右={real_target}")
            try:
                with sync_playwright() as p:
                    b_left = p.chromium.launch(headless=False, args=["--window-position=0,40", "--window-size=720,900"])
                    b_right = p.chromium.launch(headless=False, args=["--window-position=720,40", "--window-size=720,900"])
                    ctx_l = b_left.new_context(viewport={"width": 700, "height": 820}, locale="zh-CN")
                    ctx_r_kw: dict[str, Any] = {"viewport": {"width": 700, "height": 820}, "locale": "zh-CN"}
                    if self.storage_state.is_file():
                        ctx_r_kw["storage_state"] = str(self.storage_state)
                    ctx_r = b_right.new_context(**ctx_r_kw)
                    pl = ctx_l.new_page()
                    pr = ctx_r.new_page()
                    pl.goto(local_target, wait_until="domcontentloaded", timeout=20000)
                    pr.goto(real_target, wait_until="domcontentloaded", timeout=25000)
                    # Keep alive until user closes either browser window (up to 10 min)
                    end_t = time.time() + 600
                    while time.time() < end_t and b_left.is_connected() and b_right.is_connected():
                        time.sleep(2)
                    try:
                        if self.storage_state.parent.exists() and b_right.is_connected():
                            ctx_r.storage_state(path=str(self.storage_state))
                    except Exception:
                        pass
                    for br in (b_left, b_right):
                        try:
                            br.close()
                        except Exception:
                            pass
            except Exception as exc:
                self._log(f"双真机窗口退出：{exc}")

        threading.Thread(target=_worker, daemon=True).start()

    def _capture_pair_with_pages(
        self,
        *,
        item_id: str,
        label: str,
        channel: str,
        depth: int,
        local_path: str | None,
        real_url: str,
        discovered_from: str,
        page_real: Any,
        page_local: Any,
        use_cached_if_auth_blocked: bool = True,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        slug = _slug_for_url(real_url)
        right_png = self.shots_dir / f"{slug}.right.png"
        right_full_png = self.shots_dir / f"{slug}.right-full.png"
        left_png = self.shots_dir / f"{slug}.left.png"
        left_full_png = self.shots_dir / f"{slug}.left-full.png"
        diff_png = self.shots_dir / f"{slug}.diff.png"

        real_t: dict[str, Any] = {}
        local_t: dict[str, Any] = {}
        auth_blocked = False
        discovered: list[dict[str, Any]] = []
        source_mode = "live_real"

        # 1. Capture REAL authenticated site
        try:
            page_real.goto(real_url, wait_until="domcontentloaded", timeout=22000)
            if self.site_id == "feishu":
                # Heavy enterprise SPA (/next/messenger, /next/workplace, etc.) needs extra hydration wait
                for _ in range(10):
                    page_real.wait_for_timeout(800)
                    try:
                        tlen = page_real.evaluate("() => (document.body ? document.body.innerText.trim().length : 0)")
                        if int(tlen or 0) >= 140:
                            break
                    except Exception:
                        break
                page_real.wait_for_timeout(800)
            else:
                page_real.wait_for_timeout(2400)
            final_real = page_real.url
            real_host = urlparse(final_real).hostname or ""
            real_path_l = (urlparse(final_real).path or "").lower()
            real_title_pre = ""
            try:
                real_title_pre = (page_real.title() or "").strip()
            except Exception:
                pass
            if (
                AUTH_WALL_HOST_RE.search(real_host)
                or "/login" in real_path_l
                or "/signin" in real_path_l
                or "登录" in real_title_pre and len(real_title_pre) <= 14
            ):
                auth_blocked = True
                source_mode = "auth_wall"
            else:
                # Safely dismiss harmless promo/onboarding modal overlays (e.g. promo vouchers,
                # game launch popups, first-run onboarding dialogs) so visual diff measures the real page.
                try:
                    page_real.keyboard.press("Escape")
                    page_real.wait_for_timeout(250)
                    dismissed = page_real.evaluate(
                        """() => {
                          const sels = [
                            '[class*="modal"] [class*="close"]',
                            '[class*="Modal"] [class*="close"]',
                            '[class*="dialog"] [class*="close"]',
                            '[class*="Dialog"] [class*="close"]',
                            '[class*="popup"] [class*="close"]',
                            '[class*="Popup"] [class*="close"]',
                            '[role="dialog"] button[aria-label*="关"]',
                            '[role="dialog"] button[aria-label*="Close"]',
                            '[role="dialog"] button[aria-label*="close"]',
                            '.ud__modal__close',
                            '.bili-modal-close',
                            '.close-icon',
                            '.close-btn',
                          ];
                          let clicked = 0;
                          for (const sel of sels) {
                            for (const el of document.querySelectorAll(sel)) {
                              const r = el.getBoundingClientRect();
                              if (r.width < 8 || r.height < 8 || r.width > 80 || r.height > 80) continue;
                              const st = getComputedStyle(el);
                              if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) continue;
                              const txt = (el.innerText || '').trim();
                              if (txt.length > 4) continue;
                              el.click();
                              clicked += 1;
                              if (clicked >= 2) return clicked;
                            }
                          }
                          return clicked;
                        }"""
                    )
                    if dismissed:
                        page_real.wait_for_timeout(450)
                except Exception:
                    pass
                real_t = page_real.evaluate(TELEMETRY_JS)
                page_real.screenshot(path=str(right_png), full_page=False)
                try:
                    # Clamp full-page height via clip to <= 6000px for crisp fast banded diff
                    sh = min(6000, max(900, int(real_t.get("scroll_height") or 900)))
                    page_real.screenshot(path=str(right_full_png), clip={"x": 0, "y": 0, "width": 1440, "height": sh})
                except Exception:
                    pass
                for lk in real_t.get("links") or []:
                    u = str(lk.get("url") or "")
                    lbl = str(lk.get("label") or "")
                    if not u or not _same_brand_domain(u, self.real_origin):
                        continue
                    if is_low_value_seo_url(u, lbl) or DANGEROUS_TEXT_RE.search(lbl):
                        continue
                    discovered.append({"url": u, "label": lbl or u, "depth": depth + 1, "from": item_id})
        except Exception as exc:
            self._log(f"真站抓取失败 {real_url}: {exc}")

        # Fallback to existing authenticated evidence screenshot if live hit login wall
        existing = self.items.get(item_id) or {}
        if auth_blocked and use_cached_if_auth_blocked and existing.get("right_png") and Path(existing["right_png"]).is_file():
            right_png = Path(existing["right_png"])
            if existing.get("right_full_png") and Path(existing["right_full_png"]).is_file():
                right_full_png = Path(existing["right_full_png"])
            source_mode = "cached_auth_evidence"
            auth_blocked = False

        # 2. Capture LOCAL replica
        if local_path:
            try:
                page_local.goto(self.local_url + local_path, wait_until="domcontentloaded", timeout=15000)
                page_local.wait_for_timeout(1200)
                local_t = page_local.evaluate(TELEMETRY_JS)
                page_local.screenshot(path=str(left_png), full_page=False)
                try:
                    sh_l = min(6000, max(900, int(local_t.get("scroll_height") or 900)))
                    page_local.screenshot(path=str(left_full_png), clip={"x": 0, "y": 0, "width": 1440, "height": sh_l})
                except Exception:
                    pass
            except Exception as exc:
                self._log(f"本地副本抓取失败 {local_path}: {exc}")

        # 2.5 Detect PC QR-boundary upgrades and headless-degraded empty shells
        qr_boundary_upgraded = False
        headless_degraded = False
        quality_note = ""
        if not auth_blocked and local_path:
            qr_boundary_upgraded, headless_degraded, quality_note = _detect_real_capture_quality(
                real_url, real_t, local_t, site_id=self.site_id, allow_headless_degraded=True
            )
            if qr_boundary_upgraded:
                source_mode = "pc_qr_boundary"
                headless_degraded = False
            elif headless_degraded:
                # Try falling back to a rich cached authorized-browser-export screenshot first
                c_vis, c_full = self._find_cached_evidence(real_url, local_path)
                if c_vis and c_vis.is_file():
                    right_png = c_vis
                    if c_full and c_full.is_file():
                        right_full_png = c_full
                    source_mode = "cached_auth_evidence"
                    headless_degraded = False
                    quality_note = "无头实时抓取受限，已自动回退到已登录历史真站截图（如需最新实拍可用「📸 打开可见窗」）"
                else:
                    source_mode = "headless_degraded"

        # 3. Compute Visual Diff + Below-Fold Diff + Text F1 + Widget Parity
        viewport_ssim = None
        pixel_sim = None
        below_fold_ssim = None
        top_diff_zones: list[dict[str, Any]] = []
        text_f1 = None
        widget_parity = None

        if right_png.is_file() and left_png.is_file() and not auth_blocked:
            try:
                vis = pvd.compare_screenshots(right_png, left_png, annotated_out=diff_png)
                viewport_ssim = vis.get("ssim")
                pixel_sim = vis.get("pixel_similarity")
                top_diff_zones = vis.get("top_mismatch_regions") or []
            except Exception as exc:
                self._log(f"视觉对比异常 {item_id}: {exc}")

        if right_full_png.is_file() and left_full_png.is_file() and not auth_blocked:
            try:
                fp = pvd.compare_full_page_screenshots(right_full_png, left_full_png, band_height=900)
                below_fold_ssim = fp.get("below_fold_mean_ssim")
            except Exception:
                pass

        if real_t and local_t and source_mode != "cached_auth_evidence":
            try:
                f1_res = pvd.compute_text_f1(real_t.get("body_text") or "", local_t.get("body_text") or "")
                text_f1 = f1_res.get("f1")
            except Exception:
                pass
            widget_parity = _compute_widget_parity(real_t, local_t)

        rec: dict[str, Any] = {
            "id": item_id,
            "label": label or (real_t.get("title") or "").split("-")[0][:24] or item_id,
            "channel": channel or _channel_for_url(real_url),
            "depth": depth,
            "local_path": local_path,
            "real_url": real_url,
            "real_title": real_t.get("title") or existing.get("real_title") or "",
            "local_title": local_t.get("title") or "",
            "auth_blocked": auth_blocked,
            "b2b_out_of_scope": _is_b2b_out_of_scope_url(real_url),
            "qr_boundary_upgraded": qr_boundary_upgraded,
            "headless_degraded": headless_degraded,
            "quality_note": quality_note,
            "source_mode": source_mode,
            "viewport_ssim": viewport_ssim,
            "below_fold_ssim": below_fold_ssim,
            "pixel_similarity": pixel_sim,
            "text_f1": text_f1,
            "widget_parity": widget_parity,
            "top_diff_zones": top_diff_zones[:5],
            "left_png": str(left_png) if left_png.is_file() else "",
            "right_png": str(right_png) if right_png.is_file() else "",
            "diff_png": str(diff_png) if diff_png.is_file() else "",
            "left_full_png": str(left_full_png) if left_full_png.is_file() else "",
            "right_full_png": str(right_full_png) if right_full_png.is_file() else "",
            "discovered_links_count": len(discovered),
            "discovered_from": discovered_from,
            "captured_at": _now_iso(),
        }
        rec["status"] = _classify_item(rec)
        return rec, discovered

    def compare_single(self, item_id: str | None = None, local_path: str | None = None, real_url: str | None = None) -> dict[str, Any]:
        from playwright.sync_api import sync_playwright

        if item_id and item_id in self.items:
            base = self.items[item_id]
            real_url = real_url or base["real_url"]
            local_path = local_path if local_path is not None else base.get("local_path")
            label = base.get("label") or item_id
            channel = base.get("channel") or _channel_for_url(real_url)
            depth = int(base.get("depth") or 0)
            discovered_from = base.get("discovered_from") or "seed"
        else:
            assert real_url, "real_url is required"
            item_id = _slug_for_url(real_url)
            if local_path is None:
                local_path, _ = map_real_url_to_local_path(real_url, self.real_origin, site_id=self.site_id)
            label = urlparse(real_url).path or real_url
            channel = _channel_for_url(real_url)
            depth = 1
            discovered_from = "manual"

        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            ctx_r_kw: dict[str, Any] = {"viewport": {"width": 1440, "height": 900}, "locale": "zh-CN"}
            if self.storage_state.is_file():
                ctx_r_kw["storage_state"] = str(self.storage_state)
            ctx_r = b.new_context(**ctx_r_kw)
            ctx_l = b.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN")
            pr = ctx_r.new_page()
            pl = ctx_l.new_page()
            rec, _ = self._capture_pair_with_pages(
                item_id=item_id,
                label=label,
                channel=channel,
                depth=depth,
                local_path=local_path,
                real_url=real_url,
                discovered_from=discovered_from,
                page_real=pr,
                page_local=pl,
            )
            b.close()

        with self.lock:
            self.items[item_id] = rec
            self._save()
        return rec

    def start_infinite_explorer(
        self,
        *,
        max_depth: int = 0,
        max_pages: int = 40,
        include_seeds_only: bool = False,
        deep_drill: bool = True,
    ) -> bool:
        if self.explorer_running:
            return False
        self.explorer_stop.clear()

        B2B_LOW_PRIO_HOSTS = NON_C_END_B2B_HOSTS + ("ct.ctrip.com", "link.bilibili.com")
        SITE_HARVEST_SEEDS: dict[str, tuple[str, ...]] = {
            "ctrip": (
                "hotels_list_sh", "hotels_home", "vacations_group", "vacations_home",
                "you_travels", "you_asks", "guides_shanghai", "gifts_home", "my_home", "my_favorites", "help_home",
            ),
            "bilibili": (
                "home", "anime_home", "guochuang_home", "movie_home", "live_home",
                "mall_home", "read_home", "cheese_home", "popular_all", "popular_rank",
                "video_detail", "search_python", "channel_game", "channel_tech", "vip_home",
            ),
            "feishu": (
                "docs", "wiki", "workplace", "tasks", "contacts", "calendar", "base", "messenger", "mail",
            ),
        }

        def _normalize_fam_path(host: str, raw_path: str) -> str:
            p_norm = (raw_path or "/").rstrip("/") or "/"
            p_norm = re.sub(r"BV[0-9A-Za-z]{6,}", "{bvid}", p_norm)
            p_norm = re.sub(r"/(?:ep|ss|md|cv|av)\d+", "/{item}", p_norm)
            p_norm = re.sub(r"/\d+", "/{id}", p_norm)
            if "feishu.cn" in host or "larksuite.com" in host:
                p_norm = re.sub(r"/[A-Za-z0-9_-]{14,}", "/{token}", p_norm)
            else:
                p_norm = re.sub(r"\d+", "{id}", p_norm)
            return p_norm

        def _worker() -> None:
            from playwright.sync_api import sync_playwright

            self.explorer_running = True
            depth_desc = "无限深度" if max_depth <= 0 else f"最大深度 L{max_depth}"
            pages_desc = "无限页数" if max_pages <= 0 else f"最多 {max_pages} 页"
            self._log(f"🚀 启动 L0→L5 深度对比探索（{depth_desc}，{pages_desc}，C端优先纵深下钻）…")

            pool: list[dict[str, Any]] = []
            seen_urls: set[str] = set()
            seen_families: dict[str, int] = {}
            host_depth_counts: dict[tuple[str, int], int] = {}
            depth_visited: dict[int, int] = {}

            with self.lock:
                existing_items = list(self.items.values())
                saved_frontier = list(self.frontier)

            # Track already-captured URLs so deep_drill pushes straight into L2->L3->L4->L5 instead of repeating L0/L1
            already_captured: set[str] = set()
            for it in existing_items:
                u = it.get("real_url") or ""
                d = int(it.get("depth") or 0)
                depth_visited[d] = depth_visited.get(d, 0) + (1 if it.get("status") != "pending" else 0)
                if it.get("status") not in ("pending", "auth_required") and it.get("captured_at"):
                    already_captured.add(u)
                    seen_urls.add(u)

            def _enqueue(task: dict[str, Any]) -> None:
                u = task["real_url"]
                if u in seen_urls:
                    return
                d = int(task.get("depth") or 0)
                if max_depth > 0 and d > max_depth:
                    return
                pu = urlparse(u)
                h = (pu.hostname or "").lower()
                if _is_b2b_out_of_scope_url(u) and d >= 2:
                    return
                is_b2b = any(h == bh or h.endswith("." + bh) for bh in B2B_LOW_PRIO_HOSTS)
                max_hd = 2 if is_b2b else 8
                if d >= 1 and host_depth_counts.get((h, d), 0) >= max_hd:
                    return
                fam_path = _normalize_fam_path(h, pu.path or "/")
                fam_key = f"{h}{fam_path}"
                if seen_families.get(fam_key, 0) >= 2:
                    return
                seen_families[fam_key] = seen_families.get(fam_key, 0) + 1
                host_depth_counts[(h, d)] = host_depth_counts.get((h, d), 0) + 1
                seen_urls.add(u)
                pool.append(task)

            # 1. Enqueue saved frontier items first (re-resolve local_path in case new routes were added)
            for ft in saved_frontier:
                if isinstance(ft, dict) and ft.get("real_url"):
                    if not ft.get("local_path"):
                        ft = dict(ft)
                        ft["local_path"], _ = map_real_url_to_local_path(ft["real_url"], self.real_origin, site_id=self.site_id)
                    _enqueue(ft)

            # 2. Enqueue pending/auth_required items (or all seeds if fresh run)
            for it in sorted(existing_items, key=lambda x: (int(x.get("depth") or 0), x.get("id", ""))):
                if it["real_url"] not in seen_urls:
                    _enqueue(
                        {
                            "id": it["id"],
                            "label": it["label"],
                            "channel": it["channel"],
                            "depth": int(it.get("depth") or 0),
                            "local_path": it.get("local_path"),
                            "real_url": it["real_url"],
                            "from": it.get("discovered_from") or "seed",
                        }
                    )

            # 3. If deep_drill & we have few/no L2+ tasks in pool, seed link-harvest pass from site-specific L0/L1 pages
            has_deep = any(int(x.get("depth") or 0) >= 2 for x in pool)
            harvest_seeds: list[dict[str, Any]] = []
            if deep_drill and not include_seeds_only and not has_deep:
                by_id = {it["id"]: it for it in existing_items}
                seed_ids = SITE_HARVEST_SEEDS.get(self.site_id, ())
                for sid in seed_ids:
                    if sid in by_id:
                        harvest_seeds.append(by_id[sid])
                if not harvest_seeds:
                    # Generic fallback for any site (including Feishu tenant-rewritten IDs or new sites)
                    harvest_seeds = sorted(
                        [it for it in existing_items if it.get("status") not in ("auth_required", "b2b_out_of_scope")],
                        key=lambda x: (int(x.get("depth") or 0), x.get("id", "")),
                    )[:12]
                # Feishu renders most navigation as React click handlers (0 static <a> tags), so inject
                # authenticated tenant SPA L2-L5 sub-routes directly under self.real_origin for deep drill.
                if self.site_id == "feishu" and self.real_origin:
                    feishu_spa_deep = [
                        (2, "云盘-我的空间", "/drive/me/"),
                        (2, "云盘-共享空间", "/drive/shared/"),
                        (2, "云盘-收藏", "/drive/favorites/"),
                        (2, "云盘-回收站", "/drive/trash/"),
                        (2, "飞书妙记主页", "/minutes/home"),
                        (2, "飞书OKR", "/okr"),
                        (2, "知识库空间目录", "/wiki/spaces/"),
                        (2, "日历月视图", "/calendar/month"),
                        (2, "日历设置", "/calendar/settings"),
                        (3, "妙记-我的内容", "/minutes/me"),
                        (3, "妙记-共享给我", "/minutes/shared"),
                        (3, "妙记-回收站", "/minutes/trash"),
                        (3, "云盘-最近文档", "/drive/home/"),
                        (3, "日历日程视图", "/calendar/week"),
                        (4, "云盘-星标文档", "/drive/favorites/?tab=star"),
                        (4, "云盘-我创建的", "/drive/me/?tab=owned"),
                        (4, "知识库-全部空间", "/wiki/spaces/?tab=all"),
                        (4, "妙记-最近转写", "/minutes/home?tab=recent"),
                        (5, "妙记-AI纪要视图", "/minutes/me?view=summary"),
                        (5, "OKR-对齐视图", "/okr?tab=align"),
                        (5, "日历-会议室管理", "/calendar/settings?tab=room"),
                        (5, "云盘-回收站筛选", "/drive/trash/?filter=doc"),
                    ]
                    for dp, lbl, subpath in feishu_spa_deep:
                        u = self.real_origin.rstrip("/") + subpath
                        lp, _ = map_real_url_to_local_path(u, self.real_origin, site_id=self.site_id)
                        _enqueue(
                            {
                                "id": _slug_for_url(u),
                                "label": lbl,
                                "channel": _channel_for_url(u),
                                "depth": dp,
                                "local_path": lp,
                                "real_url": u,
                                "from": "feishu_spa_deep",
                            }
                        )

            def _pop_next_task() -> dict[str, Any]:
                # Depth-stratified priority: strongly favor under-explored deeper levels (L2 -> L3 -> L4 -> L5) and C-end hosts!
                def _score(t: dict[str, Any]) -> tuple[int, int, int]:
                    d = int(t.get("depth") or 0)
                    h = (urlparse(t["real_url"]).hostname or "").lower()
                    is_b2b = 1 if any(h == bh or h.endswith("." + bh) for bh in B2B_LOW_PRIO_HOSTS) else 0
                    # Prefer deeper levels that still have < 8 pages so we reliably drill all the way to L5!
                    need_depth = 0 if (d >= 2 and depth_visited.get(d, 0) < 8) else 1
                    return (is_b2b, need_depth, -d if d >= 2 else d)

                pool.sort(key=_score)
                return pool.pop(0)

            visited_count = 0
            try:
                with sync_playwright() as p:
                    b = p.chromium.launch(headless=True)
                    ctx_r_kw: dict[str, Any] = {"viewport": {"width": 1440, "height": 900}, "locale": "zh-CN"}
                    if self.storage_state.is_file():
                        ctx_r_kw["storage_state"] = str(self.storage_state)
                    ctx_r = b.new_context(**ctx_r_kw)
                    ctx_l = b.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN")
                    pr = ctx_r.new_page()
                    pl = ctx_l.new_page()

                    # Fast link-harvest from core C-end pages to kick off L2 frontier immediately
                    for hs in harvest_seeds:
                        if self.explorer_stop.is_set():
                            break
                        try:
                            pr.goto(hs["real_url"], wait_until="domcontentloaded", timeout=18000)
                            if self.site_id == "feishu":
                                for _ in range(8):
                                    pr.wait_for_timeout(700)
                                    try:
                                        tlen = pr.evaluate("() => (document.body ? document.body.innerText.trim().length : 0)")
                                        if int(tlen or 0) >= 140:
                                            break
                                    except Exception:
                                        break
                                pr.wait_for_timeout(600)
                            else:
                                pr.wait_for_timeout(1400)
                            rt = pr.evaluate(TELEMETRY_JS)
                            base_d = int(hs.get("depth") or 1)
                            added_here = 0
                            for lk in rt.get("links") or []:
                                u = str(lk.get("url") or "")
                                lbl = str(lk.get("label") or "")
                                if not u or not _same_brand_domain(u, self.real_origin):
                                    continue
                                if is_low_value_seo_url(u, lbl) or DANGEROUS_TEXT_RE.search(lbl) or _is_b2b_out_of_scope_url(u):
                                    continue
                                lp, _ = map_real_url_to_local_path(u, self.real_origin, site_id=self.site_id)
                                before_len = len(pool)
                                _enqueue(
                                    {
                                        "id": _slug_for_url(u),
                                        "label": (lbl or urlparse(u).path or u)[:28],
                                        "channel": _channel_for_url(u),
                                        "depth": max(2, base_d + 1),
                                        "local_path": lp,
                                        "real_url": u,
                                        "from": hs["id"],
                                    }
                                )
                                if len(pool) > before_len:
                                    added_here += 1
                            if added_here:
                                self._log(f"🌱 从 {hs['label']} 收获 {added_here} 条 L{max(2, base_d + 1)} 深层入口")
                        except Exception:
                            pass

                    while pool and not self.explorer_stop.is_set():
                        if max_pages > 0 and visited_count >= max_pages:
                            self._log(f"已达到设定上限 {max_pages} 页，自动暂停（可继续点击启动深入探索）。")
                            break
                        task = _pop_next_task()
                        depth = int(task["depth"])
                        if max_depth > 0 and depth > max_depth:
                            continue

                        self._log(f"[L{depth}] 对比中 ({visited_count + 1}): {task['label']} -> {task['real_url'][:70]}")
                        rec, discovered = self._capture_pair_with_pages(
                            item_id=task["id"],
                            label=task["label"],
                            channel=task["channel"],
                            depth=depth,
                            local_path=task.get("local_path"),
                            real_url=task["real_url"],
                            discovered_from=task.get("from") or "seed",
                            page_real=pr,
                            page_local=pl,
                        )
                        visited_count += 1
                        depth_visited[depth] = depth_visited.get(depth, 0) + 1
                        with self.lock:
                            self.items[rec["id"]] = rec
                            if not include_seeds_only:
                                for d in discovered:
                                    du = d["url"]
                                    lp, _ = map_real_url_to_local_path(du, self.real_origin, site_id=self.site_id)
                                    _enqueue(
                                        {
                                            "id": _slug_for_url(du),
                                            "label": d["label"][:28],
                                            "channel": _channel_for_url(du),
                                            "depth": d["depth"],
                                            "local_path": lp,
                                            "real_url": du,
                                            "from": rec["id"],
                                        }
                                    )
                            self.frontier = pool[:120]
                            self._save()

                        self._log(
                            f"  完成 [L{depth}] {rec['label']}: status={rec['status']} ssim={rec['viewport_ssim']} "
                            f"bf={rec['below_fold_ssim']} wp={(rec['widget_parity'] or {}).get('overall_score')} "
                            f"mode={rec['source_mode']} (新发现 {len(discovered)} 链接)"
                        )
                    b.close()
            except Exception as exc:
                self._log(f"探索进程异常：{exc}")
            finally:
                self.explorer_running = False
                self._save()
                self._log(f"✅ 本轮 L0→L5 对比探索结束，共新增对比 {visited_count} 页，队列剩余 {len(self.frontier)} 待探索路由。")

        threading.Thread(target=_worker, daemon=True).start()
        return True

    def stop_explorer(self) -> None:
        self.explorer_stop.set()
        self._log("已发送暂停信号，当前页完成后停止。")

    def summary_report(self) -> dict[str, Any]:
        with self.lock:
            items = list(self.items.values())
        counts = {
            "aligned": 0,
            "needs_polish": 0,
            "major_gap": 0,
            "upgraded_from_qr": 0,
            "headless_degraded": 0,
            "b2b_out_of_scope": 0,
            "missing_route": 0,
            "auth_required": 0,
            "pending": 0,
        }
        ssims: list[float] = []
        bf_ssims: list[float] = []
        wps: list[float] = []
        by_depth: dict[str, int] = {}
        for it in items:
            st = it.get("status") or "pending"
            counts[st] = counts.get(st, 0) + 1
            dk = f"L{int(it.get('depth') or 0)}"
            by_depth[dk] = by_depth.get(dk, 0) + 1
            # Exclude QR-boundary upgrades and headless-degraded empty shells from dragging down true SSIM/parity means
            if st in EXCLUDED_FROM_MEAN_STATUSES:
                continue
            if isinstance(it.get("viewport_ssim"), (int, float)):
                ssims.append(float(it["viewport_ssim"]))
            if isinstance(it.get("below_fold_ssim"), (int, float)):
                bf_ssims.append(float(it["below_fold_ssim"]))
            wp = (it.get("widget_parity") or {}).get("overall_score")
            if isinstance(wp, (int, float)):
                wps.append(float(wp))

        return {
            "site_id": self.site_id,
            "local_url": self.local_url,
            "real_origin": self.real_origin,
            "auth_status": self.auth_status,
            "explorer_running": self.explorer_running,
            "login_window_open": self.login_window_open,
            "visible_snap_open": self.visible_snap_open,
            "visible_snap_url": self.visible_snap_url,
            "total_items": len(items),
            "comparable_count": len(ssims),
            "frontier_count": len(self.frontier),
            "status_counts": counts,
            "depth_counts": by_depth,
            "mean_viewport_ssim": round(sum(ssims) / len(ssims), 4) if ssims else None,
            "mean_below_fold_ssim": round(sum(bf_ssims) / len(bf_ssims), 4) if bf_ssims else None,
            "mean_widget_parity": round(sum(wps) / len(wps), 4) if wps else None,
            "worst_gaps": sorted(
                [i for i in items if i.get("status") in ("missing_route", "major_gap", "needs_polish")],
                key=lambda x: (0 if x.get("status") == "missing_route" else 1, x.get("viewport_ssim") if x.get("viewport_ssim") is not None else 0.0),
            )[:15],
        }


WORKBENCH_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Web-Anything 左右真假对比与无限深度探索平台</title>
<style>
  *, *::before, *::after { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; height: 100%; background: #0d1117; color: #e6edf3; font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif; font-size: 13px; overflow: hidden; }
  .app { display: grid; grid-template-rows: 54px 1fr; height: 100vh; }
  .topbar { background: #161b22; border-bottom: 1px solid #30363d; display: flex; align-items: center; justify-content: space-between; padding: 0 16px; gap: 12px; }
  .brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 14px; color: #fff; white-space: nowrap; }
  .brand-badge { background: linear-gradient(135deg, #0086f6, #58a6ff); color: #fff; padding: 2px 8px; border-radius: 12px; font-size: 11px; }
  .kpis { display: flex; align-items: center; gap: 14px; font-size: 12px; color: #8b949e; }
  .kpi strong { color: #f0f6fc; font-size: 13px; margin-left: 3px; }
  .kpi.bad strong { color: #f85149; }
  .kpi.warn strong { color: #d29922; }
  .kpi.ok strong { color: #3fb950; }
  .kpi.info strong { color: #39c5cf; }
  .actions { display: flex; align-items: center; gap: 8px; flex-wrap: nowrap; }
  .btn { border: 1px solid #30363d; background: #21262d; color: #e6edf3; border-radius: 6px; padding: 6px 11px; font-size: 12px; font-weight: 500; cursor: pointer; white-space: nowrap; }
  .btn:hover { background: #30363d; }
  .btn-blue { background: #1f6feb; border-color: #388bfd; color: #fff; }
  .btn-blue:hover { background: #388bfd; }
  .btn-orange { background: #d97706; border-color: #f59e0b; color: #fff; }
  .btn-green { background: #238636; border-color: #2ea043; color: #fff; }
  .btn-red { background: #da3633; border-color: #f85149; color: #fff; }
  .auth-pill { padding: 4px 10px; border-radius: 14px; font-size: 11px; font-weight: 600; white-space: nowrap; }
  .auth-pill.ok { background: rgba(46,160,67,.18); color: #3fb950; border: 1px solid rgba(63,185,80,.4); }
  .auth-pill.no { background: rgba(210,153,34,.18); color: #e3b341; border: 1px solid rgba(227,179,65,.4); }

  .workspace { display: grid; grid-template-columns: 310px 1fr; min-height: 0; }
  .sidebar { background: #161b22; border-right: 1px solid #30363d; display: flex; flex-direction: column; min-height: 0; }
  .side-filters { padding: 10px; border-bottom: 1px solid #30363d; display: flex; flex-direction: column; gap: 8px; }
  .side-filters input, .side-filters select { width: 100%; background: #0d1117; color: #e6edf3; border: 1px solid #30363d; border-radius: 6px; padding: 6px 8px; font-size: 12px; }
  .chip-row { display: flex; flex-wrap: wrap; gap: 4px; }
  .chip { padding: 3px 8px; border-radius: 10px; font-size: 11px; cursor: pointer; background: #21262d; color: #8b949e; border: 1px solid #30363d; }
  .chip.active { background: #1f6feb; color: #fff; border-color: #388bfd; }
  .route-list { flex: 1; overflow-y: auto; padding: 6px; }
  .route-item { padding: 9px 10px; border-radius: 6px; margin-bottom: 5px; cursor: pointer; border: 1px solid transparent; background: #0d1117; }
  .route-item:hover { border-color: #388bfd; }
  .route-item.active { background: #1c2d42; border-color: #58a6ff; }
  .ri-top { display: flex; justify-content: space-between; align-items: center; gap: 6px; margin-bottom: 4px; }
  .ri-title { font-weight: 600; color: #f0f6fc; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .ri-meta { display: flex; justify-content: space-between; align-items: center; gap: 6px; font-size: 11px; color: #8b949e; }
  .ri-meta > span:first-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; flex: 1; }
  .ri-meta > span:last-child { white-space: nowrap; flex-shrink: 0; }
  .badge { font-size: 10px; padding: 1px 6px; border-radius: 8px; font-weight: 600; white-space: nowrap; }
  .b-aligned { background: rgba(46,160,67,.2); color: #3fb950; }
  .b-needs_polish { background: rgba(210,153,34,.2); color: #e3b341; }
  .b-major_gap { background: rgba(248,81,73,.2); color: #ff7b72; }
  .b-upgraded_from_qr { background: rgba(57,197,207,.2); color: #56d4dd; }
  .b-headless_degraded { background: rgba(210,153,34,.22); color: #f0b72f; }
  .b-b2b_out_of_scope { background: rgba(110,118,129,.22); color: #9ea7b3; }
  .b-missing_route { background: rgba(163,113,247,.25); color: #d2a8ff; }
  .b-auth_required { background: rgba(139,148,158,.2); color: #8b949e; }
  .b-pending { background: #21262d; color: #8b949e; }
  .ctx-banner { padding: 10px 14px; font-size: 12px; display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; border-bottom: 1px solid #30363d; }
  .ctx-banner.qr { background: rgba(57,197,207,.14); color: #79e2ea; }
  .ctx-banner.degraded { background: rgba(210,153,34,.16); color: #f2cc60; }
  .ctx-banner.vsnap { background: rgba(46,160,67,.14); color: #56d364; }

  .main { display: flex; flex-direction: column; min-height: 0; background: #0d1117; }
  .detail-bar { background: #161b22; border-bottom: 1px solid #30363d; padding: 8px 14px; display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
  .mode-tabs { display: flex; gap: 4px; }
  .mode-tab { padding: 5px 10px; border-radius: 6px; background: #21262d; color: #8b949e; cursor: pointer; font-size: 12px; border: 1px solid #30363d; }
  .mode-tab.active { background: #1f6feb; color: #fff; border-color: #388bfd; }
  .metric-pills { display: flex; gap: 10px; font-size: 12px; align-items: center; }
  .mpill { background: #0d1117; border: 1px solid #30363d; border-radius: 6px; padding: 4px 8px; }
  .mpill strong { color: #58a6ff; }

  .stage { flex: 1; min-height: 0; display: grid; grid-template-columns: 1fr 1fr; gap: 8px; padding: 8px; overflow: hidden; }
  .stage.single { grid-template-columns: 1fr; }
  .pane { background: #161b22; border: 1px solid #30363d; border-radius: 8px; display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
  .pane-hd { padding: 7px 12px; background: #1c2128; border-bottom: 1px solid #30363d; display: flex; justify-content: space-between; align-items: center; font-size: 12px; }
  .pane-hd a { color: #58a6ff; text-decoration: none; max-width: 65%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .pane-bd { flex: 1; min-height: 0; overflow: auto; background: #fff; position: relative; }
  .pane-bd.dark { background: #0d1117; color: #e6edf3; padding: 14px; }
  .pane-bd.iframe-host { overflow: hidden; }
  .iframe-scale-wrap { width: 1440px; transform-origin: 0 0; position: relative; }
  .iframe-scale-wrap iframe { width: 1440px; border: 0; display: block; background: #fff; }
  .pane-bd img { width: 100%; height: auto; display: block; }
  .empty-state { padding: 48px 24px; text-align: center; color: #8b949e; background: #0d1117; height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; }

  .anatomy-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; padding: 14px; overflow-y: auto; height: 100%; }
  .acard { background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 14px; }
  .acard h3 { margin: 0 0 10px; font-size: 14px; color: #f0f6fc; }
  .atable { width: 100%; border-collapse: collapse; font-size: 12px; }
  .atable th, .atable td { padding: 7px 8px; border-bottom: 1px solid #21262d; text-align: left; }
  .atable th { color: #8b949e; }
  .tag-miss { display: inline-block; margin: 3px 4px 3px 0; padding: 3px 8px; border-radius: 10px; background: rgba(248,81,73,.16); border: 1px solid rgba(248,81,73,.35); color: #ff7b72; font-size: 11px; }
  .log-drawer { height: 124px; background: #0b0f14; border-top: 1px solid #30363d; padding: 8px 12px; overflow-y: auto; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; color: #8b949e; line-height: 1.55; }
</style>
</head>
<body>
<div class="app">
  <header class="topbar">
    <div class="brand">
      <span class="brand-badge">Web-Anything Diff Studio</span>
      <span>左右真假对比 & 无限深度探索平台</span>
    </div>
    <div class="kpis" id="kpi-bar">加载中…</div>
    <div class="actions">
      <span class="auth-pill no" id="auth-pill">检测登录态…</span>
      <button class="btn btn-orange" onclick="openLoginWindow()">🔐 真站登录</button>
      <button class="btn btn-green" id="btn-explore" onclick="startExplore()">▶ 深度探索对比</button>
      <button class="btn btn-red" id="btn-stop" style="display:none" onclick="stopExplore()">⏸ 暂停</button>
      <button class="btn" onclick="openPairedBrowsers()">🪟 双真机窗口</button>
    </div>
  </header>

  <div class="workspace">
    <aside class="sidebar">
      <div class="side-filters">
        <input id="q-filter" type="text" placeholder="搜频道、页面名或 URL…" oninput="renderList()">
        <div class="chip-row" id="status-chips">
          <span class="chip active" data-st="all" onclick="setStatusFilter('all', this)">全部</span>
          <span class="chip" data-st="missing_route" onclick="setStatusFilter('missing_route', this)">未实现</span>
          <span class="chip" data-st="major_gap" onclick="setStatusFilter('major_gap', this)">差距大</span>
          <span class="chip" data-st="needs_polish" onclick="setStatusFilter('needs_polish', this)">待打磨</span>
          <span class="chip" data-st="aligned" onclick="setStatusFilter('aligned', this)">已对齐</span>
          <span class="chip" data-st="upgraded_from_qr" onclick="setStatusFilter('upgraded_from_qr', this)">功能超越</span>
          <span class="chip" data-st="headless_degraded" onclick="setStatusFilter('headless_degraded', this)">无头受限</span>
          <span class="chip" data-st="b2b_out_of_scope" onclick="setStatusFilter('b2b_out_of_scope', this)">非C端/B2B</span>
          <span class="chip" data-st="auth_required" onclick="setStatusFilter('auth_required', this)">需登录</span>
        </div>
        <div style="display:flex;gap:6px;">
          <select id="depth-select" title="最大探索深度">
            <option value="0">深度：无限 (BFS)</option>
            <option value="2">最大深度 L2</option>
            <option value="3" selected>最大深度 L3</option>
            <option value="5">最大深度 L5</option>
          </select>
          <select id="pages-select" title="本轮最多探索页数">
            <option value="34">仅对比34核心页</option>
            <option value="60" selected>探索 60 页</option>
            <option value="150">探索 150 页</option>
            <option value="0">无限页数</option>
          </select>
        </div>
      </div>
      <div class="route-list" id="route-list"></div>
    </aside>

    <section class="main">
      <div class="detail-bar">
        <div class="mode-tabs">
          <button class="mode-tab active" data-mode="live_split" onclick="setViewMode('live_split', this)">左实时可点 / 右真站长图</button>
          <button class="mode-tab" data-mode="shot_split" onclick="setViewMode('shot_split', this)">左右同屏截图对比</button>
          <button class="mode-tab" data-mode="diff_overlay" onclick="setViewMode('diff_overlay', this)">Top-5 差异红框图</button>
          <button class="mode-tab" data-mode="anatomy" onclick="setViewMode('anatomy', this)">控件与缺失功能解剖</button>
        </div>
        <div class="metric-pills" id="item-metrics"></div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          <button class="btn btn-blue" onclick="recaptureCurrent()">🔄 实时重抓对比</button>
          <button class="btn btn-orange" id="btn-vsnap-open" onclick="openVisibleSnap()" title="用正常可见 Chromium 打开当前真站页面（无头受限页如机票/火车票/订单专用）">📸 打开可见窗</button>
          <button class="btn btn-green" id="btn-vsnap-cap" onclick="captureVisibleSnap()" title="把可见窗里已加载好的真实页面直接抓拍并与左侧本地副本做像素与控件对比">📸 抓拍可见窗对比</button>
          <button class="btn" id="btn-vsnap-close" style="display:none" onclick="closeVisibleSnap()">✖ 关可见窗</button>
        </div>
      </div>

      <div class="stage" id="stage"></div>
      <div class="log-drawer" id="log-drawer"></div>
    </section>
  </div>
</div>

<script>
let STATE = { items: [], summary: {}, logs: [] };
let ACTIVE_ID = 'hotels_list_sh';
let STATUS_FILTER = 'all';
let VIEW_MODE = 'live_split';

const STATUS_LABELS = {
  aligned: ['已对齐', 'b-aligned'],
  needs_polish: ['待打磨', 'b-needs_polish'],
  major_gap: ['差距大', 'b-major_gap'],
  upgraded_from_qr: ['🚀 功能超越', 'b-upgraded_from_qr'],
  headless_degraded: ['⚠️ 无头受限', 'b-headless_degraded'],
  b2b_out_of_scope: ['🏢 非C端/B2B', 'b-b2b_out_of_scope'],
  missing_route: ['路由未实现', 'b-missing_route'],
  auth_required: ['需真站登录', 'b-auth_required'],
  pending: ['待对比', 'b-pending'],
};

const SOURCE_LABELS = {
  live_real: '真站实时抓拍',
  visible_browser_snap: '📸 可见真站实拍',
  cached_auth_evidence: '已登录历史真站截图',
  pc_qr_boundary: '真站 PC 扫码引流页',
  headless_degraded: '无头受限(需可见窗实拍)',
  auth_wall: '登录墙拦截',
  pending: '待抓取',
};

function fmtPct(v) { return (v === null || v === undefined) ? '--' : (v * 100).toFixed(1) + '%'; }

async function refresh() {
  const r = await fetch('/api/state');
  STATE = await r.json();
  if (!STATE.items.find(x => x.id === ACTIVE_ID) && STATE.items.length) {
    ACTIVE_ID = STATE.items[0].id;
  }
  renderTopbar();
  renderList();
  renderStage();
  renderLogs();
}

function renderTopbar() {
  const s = STATE.summary || {};
  const sc = s.status_counts || {};
  const dc = s.depth_counts || {};
  const depthTxt = Object.keys(dc).sort().map(k => `${k}:${dc[k]}`).join(' ');
  document.getElementById('kpi-bar').innerHTML =
    `<span class="kpi">已探路由<strong>${s.total_items || 0}</strong></span>` +
    `<span class="kpi">深度<strong>${depthTxt || 'L0'}</strong></span>` +
    `<span class="kpi" title="仅统计可公平对比的 ${s.comparable_count || 0} 页（已自动剔除 PC 扫码页与无头空壳页）">均SSIM<strong>${s.mean_viewport_ssim ?? '--'}</strong></span>` +
    `<span class="kpi">均控件对齐<strong>${fmtPct(s.mean_widget_parity)}</strong></span>` +
    `<span class="kpi bad">差距大/未实现<strong>${(sc.major_gap || 0) + (sc.missing_route || 0)}</strong></span>` +
    `<span class="kpi info">功能超越<strong>${sc.upgraded_from_qr || 0}</strong></span>` +
    `<span class="kpi warn">无头受限<strong>${sc.headless_degraded || 0}</strong></span>` +
    `<span class="kpi ok">已对齐<strong>${sc.aligned || 0}</strong></span>`;
  const auth = s.auth_status || {};
  const pill = document.getElementById('auth-pill');
  pill.className = 'auth-pill ' + (auth.authenticated ? 'ok' : 'no');
  pill.textContent = auth.authenticated ? '✅ 真站已登录' : (s.login_window_open ? '⏳ 等待弹窗登录完成…' : '⚠️ 真站未登录/已过期');
  pill.title = auth.note || '';
  document.getElementById('btn-explore').style.display = s.explorer_running ? 'none' : '';
  document.getElementById('btn-stop').style.display = s.explorer_running ? '' : 'none';
  const vsnapOpen = !!s.visible_snap_open;
  document.getElementById('btn-vsnap-close').style.display = vsnapOpen ? '' : 'none';
  document.getElementById('btn-vsnap-open').textContent = vsnapOpen ? '📸 在可见窗打开此页' : '📸 打开可见窗';
  document.getElementById('btn-vsnap-cap').style.opacity = vsnapOpen ? '1' : '0.72';
}

function setStatusFilter(st, el) {
  STATUS_FILTER = st;
  document.querySelectorAll('#status-chips .chip').forEach(c => c.classList.toggle('active', c === el));
  renderList();
}

function setViewMode(m, el) {
  VIEW_MODE = m;
  document.querySelectorAll('.mode-tab').forEach(b => b.classList.toggle('active', b === el));
  renderStage();
}

function renderList() {
  const q = (document.getElementById('q-filter').value || '').trim().toLowerCase();
  const list = STATE.items.filter(it => {
    if (STATUS_FILTER !== 'all' && it.status !== STATUS_FILTER) return false;
    if (q && !(it.label + ' ' + it.channel + ' ' + (it.local_path || '') + ' ' + it.real_url).toLowerCase().includes(q)) return false;
    return true;
  });
  document.getElementById('route-list').innerHTML = list.map(it => {
    const [lbl, cls] = STATUS_LABELS[it.status] || ['待对比', 'b-pending'];
    const ssimTxt = it.viewport_ssim != null ? `SSIM ${it.viewport_ssim}` : '未抓';
    const wp = it.widget_parity ? `控件 ${fmtPct(it.widget_parity.overall_score)}` : '';
    return `<div class="route-item ${it.id === ACTIVE_ID ? 'active' : ''}" onclick="selectItem('${it.id}')">
      <div class="ri-top">
        <span class="ri-title">[L${it.depth}] ${it.label}</span>
        <span class="badge ${cls}">${lbl}</span>
      </div>
      <div class="ri-meta">
        <span>${it.channel} · ${it.local_path || '❌ 无本地路由'}</span>
        <span>${ssimTxt} ${wp}</span>
      </div>
    </div>`;
  }).join('') || '<div style="padding:20px;color:#8b949e;text-align:center;">无匹配路由</div>';
}

function selectItem(id) {
  ACTIVE_ID = id;
  renderList();
  renderStage();
}

function renderStage() {
  const it = STATE.items.find(x => x.id === ACTIVE_ID);
  const stage = document.getElementById('stage');
  const metrics = document.getElementById('item-metrics');
  if (!it) { stage.innerHTML = ''; return; }

  const wp = it.widget_parity || {};
  metrics.innerHTML =
    `<span class="mpill">首屏SSIM <strong>${it.viewport_ssim ?? '--'}</strong></span>` +
    `<span class="mpill">全页SSIM <strong>${it.below_fold_ssim ?? '--'}</strong></span>` +
    `<span class="mpill">文本F1 <strong>${it.text_f1 ?? '--'}</strong></span>` +
    `<span class="mpill">控件对齐 <strong>${fmtPct(wp.overall_score)}</strong></span>` +
    `<span class="mpill">来源 <strong>${it.source_mode || '--'}</strong></span>`;

  const ts = encodeURIComponent(it.captured_at || Date.now());
  const localFullUrl = it.local_path ? (STATE.summary.local_url + it.local_path) : '';

  if (VIEW_MODE === 'diff_overlay') {
    stage.className = 'stage single';
    stage.innerHTML = `<div class="pane">
      <div class="pane-hd"><span>左：真站参考 (1440×900) ｜ 右：本地副本 + Top-5 差异红框</span><a href="${it.real_url}" target="_blank">${it.real_url}</a></div>
      <div class="pane-bd dark">${it.diff_png ? `<img src="/api/shot/${it.id}/diff?t=${ts}" alt="diff">` : '<div class="empty-state">尚未生成差异图，请点击右上角「🔄 实时重抓此页对比」或「▶ 深度探索对比」</div>'}</div>
    </div>`;
    return;
  }

  if (VIEW_MODE === 'anatomy') {
    stage.className = 'stage single';
    const rc = wp.real_counts || {}, lc = wp.local_counts || {}, ratios = wp.dimension_ratios || {};
    const rows = [
      ['标题模块 (headings)', rc.headings, lc.headings, ratios.headings],
      ['标签页 (tabs)', rc.tabs, lc.tabs, ratios.tabs],
      ['筛选控件 (filters)', rc.filters, lc.filters, ratios.filters],
      ['按钮 (buttons)', rc.buttons, lc.buttons, ratios.buttons],
      ['输入控件 (inputs)', rc.inputs, lc.inputs, ratios.inputs],
      ['表单 (forms)', rc.forms, lc.forms, ratios.forms],
      ['可见图片 (imgs)', rc.visible_imgs, lc.visible_imgs, null],
      ['页面总高度 (px)', wp.real_height, wp.local_height, wp.height_ratio],
    ].map(([n, r, l, rat]) => `<tr><td>${n}</td><td>${r ?? '--'}</td><td>${l ?? '--'}</td><td>${rat != null ? fmtPct(rat) : '--'}</td></tr>`).join('');

    const missTags = (arr) => (arr && arr.length) ? arr.map(x => `<span class="tag-miss">${x}</span>`).join('') : '<span style="color:#3fb950;">无明显缺失</span>';
    const zones = (it.top_diff_zones || []).map(z => `<li><strong>${z.zone}</strong> — 差异度 ${z.diff_score}</li>`).join('') || '<li>暂无</li>';

    stage.innerHTML = `<div class="anatomy-grid">
      <div class="acard">
        <h3>控件与结构对齐明细（真站 vs 本地副本）</h3>
        <table class="atable"><thead><tr><th>维度</th><th>真站</th><th>本地副本</th><th>对齐比</th></tr></thead><tbody>${rows}</tbody></table>
        <h3 style="margin-top:16px;">Top-5 视觉差异热区</h3>
        <ul style="margin:0;padding-left:18px;color:#c9d1d9;line-height:1.8;">${zones}</ul>
      </div>
      <div class="acard">
        <h3>真站存在但本地副本缺失的 Tab / 导航</h3>
        <div>${missTags(wp.missing_tabs)}</div>
        <h3 style="margin-top:14px;">真站存在但本地副本缺失的筛选条件</h3>
        <div>${missTags(wp.missing_filters)}</div>
        <h3 style="margin-top:14px;">真站存在但本地副本缺失的板块标题</h3>
        <div>${missTags(wp.missing_headings)}</div>
      </div>
    </div>`;
    return;
  }

  stage.className = 'stage';
  const leftBody = (VIEW_MODE === 'live_split')
    ? (localFullUrl ? `<div class="iframe-scale-wrap" id="left-iframe-wrap"><iframe src="${localFullUrl}"></iframe></div>` : `<div class="empty-state">❌ 本地副本尚未实现该路由<br><small>真站：${it.real_url}</small></div>`)
    : (it.left_full_png || it.left_png ? `<img src="/api/shot/${it.id}/${it.left_full_png ? 'left_full' : 'left'}?t=${ts}" alt="local">` : `<div class="empty-state">尚未截取本地图，点击「🔄 实时重抓此页对比」</div>`);

  const rightBody = it.auth_blocked
    ? `<div class="empty-state">🔒 真站此页需要登录账号才能查看<br><button class="btn btn-orange" onclick="openLoginWindow()">🔐 点击弹出真站登录窗口</button></div>`
    : (it.right_full_png || it.right_png
        ? `<img src="/api/shot/${it.id}/${it.right_full_png ? 'right_full' : 'right'}?t=${ts}" alt="real">`
        : `<div class="empty-state">尚未抓取真站截图，点击「🔄 实时重抓对比」或「📸 打开可见窗」</div>`);

  let rightBanner = '';
  if (it.status === 'headless_degraded') {
    rightBanner = `<div class="ctx-banner degraded">
      <span>⚠️ ${it.quality_note || '真站此页在无头模式下返回空壳/受限，已从均值中剔除。'}</span>
      <span style="display:flex;gap:6px;">
        <button class="btn btn-orange" onclick="openVisibleSnap()">📸 打开可见窗</button>
        <button class="btn btn-green" onclick="captureVisibleSnap()">📸 抓拍可见窗对比</button>
      </span>
    </div>`;
  } else if (it.status === 'upgraded_from_qr') {
    rightBanner = `<div class="ctx-banner qr">
      <span>🚀 ${it.quality_note || '真站 PC 端仅展示扫码引流页，本地已升级为完整可订交易页（不计入 PC SSIM 惩罚）。'}</span>
    </div>`;
  } else if (it.source_mode === 'visible_browser_snap') {
    rightBanner = `<div class="ctx-banner vsnap">
      <span>${it.quality_note || '📸 当前对比来自用户可见真实浏览器实拍'}</span>
    </div>`;
  }

  const srcLbl = SOURCE_LABELS[it.source_mode] || it.source_mode || '真站实时抓拍';
  stage.innerHTML = `
    <div class="pane">
      <div class="pane-hd"><span>🟦 左：我的本地副本 (${VIEW_MODE === 'live_split' ? '实时可点击 · 1440px等比缩放' : '全页截图'})</span><a href="${localFullUrl || '#'}" target="_blank">${it.local_path || '未实现'}</a></div>
      <div class="pane-bd ${VIEW_MODE === 'live_split' && localFullUrl ? 'iframe-host' : ''}" id="left-pane-bd">${leftBody}</div>
    </div>
    <div class="pane">
      <div class="pane-hd"><span>🟩 右：真实站点 (${STATE.summary.site_id || 'target'} · ${srcLbl})</span><a href="${it.real_url}" target="_blank">${it.real_url}</a></div>
      ${rightBanner}
      <div class="pane-bd">${rightBody}</div>
    </div>`;
  fitScaledIframes();
}

function fitScaledIframes() {
  const host = document.getElementById('left-pane-bd');
  const wrap = document.getElementById('left-iframe-wrap');
  if (!host || !wrap) return;
  const iframe = wrap.querySelector('iframe');
  const w = host.clientWidth || 560;
  const h = host.clientHeight || 600;
  const scale = Math.min(1, w / 1440);
  wrap.style.transform = `scale(${scale})`;
  wrap.style.height = `${Math.ceil(h / scale)}px`;
  if (iframe) iframe.style.height = `${Math.ceil(h / scale)}px`;
}
window.addEventListener('resize', fitScaledIframes);

function renderLogs() {
  const el = document.getElementById('log-drawer');
  el.innerHTML = (STATE.logs || []).slice(-30).map(l => `<div>${l}</div>`).join('');
  el.scrollTop = el.scrollHeight;
}

let PREV_AUTH = null;
async function openLoginWindow() {
  await fetch('/api/auth/login-window', { method: 'POST' });
  refresh();
}
async function startExplore() {
  const max_depth = parseInt(document.getElementById('depth-select').value, 10);
  const max_pages = parseInt(document.getElementById('pages-select').value, 10);
  await fetch('/api/explore/start', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ max_depth, max_pages, include_seeds_only: max_pages === 34 }),
  });
  refresh();
}
async function stopExplore() {
  await fetch('/api/explore/stop', { method: 'POST' });
  refresh();
}
async function recaptureCurrent() {
  await fetch('/api/compare/single', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ item_id: ACTIVE_ID }),
  });
  refresh();
}
async function openVisibleSnap() {
  const it = STATE.items.find(x => x.id === ACTIVE_ID) || {};
  await fetch('/api/visible-snap/open', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ real_url: it.real_url || '' }),
  });
  refresh();
}
async function captureVisibleSnap() {
  const btn = document.getElementById('btn-vsnap-cap');
  const prev = btn.textContent;
  btn.textContent = '⏳ 抓拍对比中…';
  try {
    const r = await fetch('/api/visible-snap/capture', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ item_id: ACTIVE_ID }),
    });
    const res = await r.json();
    if (!res.ok) alert(res.error || '抓拍失败，请先点击「📸 打开可见窗」');
  } finally {
    btn.textContent = prev;
  }
  refresh();
}
async function closeVisibleSnap() {
  await fetch('/api/visible-snap/close', { method: 'POST' });
  refresh();
}
async function openPairedBrowsers() {
  const it = STATE.items.find(x => x.id === ACTIVE_ID) || {};
  await fetch('/api/paired-browsers', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ local_path: it.local_path || '/', real_url: it.real_url || '' }),
  });
}

refresh();
setInterval(async () => {
  if (STATE.summary && (STATE.summary.explorer_running || STATE.summary.login_window_open || STATE.summary.visible_snap_open)) {
    const wasAuth = !!(STATE.summary.auth_status && STATE.summary.auth_status.authenticated);
    await refresh();
    const nowAuth = !!(STATE.summary && STATE.summary.auth_status && STATE.summary.auth_status.authenticated);
    if (!wasAuth && nowAuth) {
      const cur = (STATE.items || []).find(x => x.id === ACTIVE_ID);
      if (cur && cur.auth_blocked) recaptureCurrent();
    }
  }
}, 2500);
</script>
</body>
</html>
"""


def create_app(state: DiffWorkbenchState) -> Flask:
    app = Flask(__name__)

    @app.get("/")
    def index():
        return render_template_string(WORKBENCH_HTML)

    @app.get("/api/state")
    def api_state():
        with state.lock:
            items = sorted(state.items.values(), key=lambda x: (int(x.get("depth") or 0), x.get("channel", ""), x.get("id", "")))
            logs = list(state.explorer_log[-80:])
        return jsonify({"items": items, "summary": state.summary_report(), "logs": logs})

    @app.get("/api/gap-report")
    def api_gap_report():
        return jsonify(state.summary_report())

    @app.post("/api/auth/check")
    def api_auth_check():
        return jsonify(state.check_auth_state())

    @app.post("/api/auth/login-window")
    def api_auth_login():
        started = state.open_login_window_async()
        return jsonify({"started": started})

    @app.post("/api/explore/start")
    def api_explore_start():
        body = request.get_json(silent=True) or {}
        started = state.start_infinite_explorer(
            max_depth=int(body.get("max_depth", 0)),
            max_pages=int(body.get("max_pages", 60)),
            include_seeds_only=bool(body.get("include_seeds_only", False)),
        )
        return jsonify({"started": started})

    @app.post("/api/explore/stop")
    def api_explore_stop():
        state.stop_explorer()
        return jsonify({"stopped": True})

    @app.post("/api/compare/single")
    def api_compare_single():
        body = request.get_json(silent=True) or {}
        rec = state.compare_single(
            item_id=body.get("item_id"),
            local_path=body.get("local_path"),
            real_url=body.get("real_url"),
        )
        return jsonify(rec)

    @app.post("/api/paired-browsers")
    def api_paired_browsers():
        body = request.get_json(silent=True) or {}
        state.launch_paired_browsers_async(
            local_path=body.get("local_path") or "/",
            real_url=body.get("real_url") or "",
        )
        return jsonify({"launched": True})

    @app.post("/api/visible-snap/open")
    def api_visible_snap_open():
        body = request.get_json(silent=True) or {}
        return jsonify(state.open_visible_snap_window(real_url=body.get("real_url") or ""))

    @app.post("/api/visible-snap/capture")
    def api_visible_snap_capture():
        body = request.get_json(silent=True) or {}
        item_id = body.get("item_id") or ""
        res = state.capture_visible_snap(item_id=item_id)
        return jsonify(res), (200 if res.get("ok") else 400)

    @app.post("/api/visible-snap/close")
    def api_visible_snap_close():
        return jsonify(state.close_visible_snap_window())

    @app.get("/api/shot/<item_id>/<kind>")
    def api_shot(item_id: str, kind: str):
        it = state.items.get(item_id)
        if not it:
            return ("not found", 404)
        key_map = {"left": "left_png", "right": "right_png", "diff": "diff_png", "left_full": "left_full_png", "right_full": "right_full_png"}
        p = Path(it.get(key_map.get(kind, "")) or "")
        if not p.is_file():
            return ("not found", 404)
        return send_file(p)

    return app


def main() -> int:
    ap = argparse.ArgumentParser(description="Side-by-Side Live Comparison & Infinite-Depth Explorer Workbench")
    ap.add_argument("--site-id", default="ctrip")
    ap.add_argument("--local-url", default="http://127.0.0.1:5189")
    ap.add_argument("--real-origin", default="https://www.ctrip.com")
    ap.add_argument("--storage-state", type=Path, required=True)
    ap.add_argument("--evidence-dir", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, required=True)
    ap.add_argument("--port", type=int, default=5191)
    ap.add_argument("--auto-explore", action="store_true", help="Immediately kick off deep exploration on boot")
    ap.add_argument("--max-depth", type=int, default=3)
    ap.add_argument("--max-pages", type=int, default=50)
    args = ap.parse_args()

    st = DiffWorkbenchState(
        site_id=args.site_id,
        local_url=args.local_url,
        real_origin=args.real_origin,
        storage_state=args.storage_state,
        evidence_dir=args.evidence_dir,
        work_dir=args.work_dir,
    )
    st.check_auth_state()
    if args.auto_explore:
        st.start_infinite_explorer(max_depth=args.max_depth, max_pages=args.max_pages)

    flask_app = create_app(st)
    flask_app.run(host="127.0.0.1", port=args.port, debug=False, threaded=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
