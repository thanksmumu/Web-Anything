"""Bilibili Web Application — Source-grounded local Flask + SQLite site with full login state."""

from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import re
import secrets
import time
from typing import Any

from flask import Flask, abort, jsonify, make_response, redirect, render_template, request, url_for
from markupsafe import Markup, escape

from db import (
    DEFAULT_ACTIVE_UID,
    ensure_runtime_db,
    get_conn,
    hash_password,
    record_sync_event,
    reset_runtime_db,
    verify_password,
)
from desktop_surface import desktop_bp
from mobile_surface import mobile_bp
from triple_workbench import triple_bp


ROOT = Path(__file__).resolve().parent
SITE_ID = "bilibili"

CHANNEL_ROWS = [
    ["番剧", "国创", "综艺", "动画", "鬼畜", "舞蹈", "娱乐", "科技数码", "美食", "汽车", "体育运动"],
    ["电影", "电视剧", "纪录片", "游戏", "音乐", "影视", "知识", "资讯", "小剧场", "时尚美妆", "VLOG"],
]
ALL_CHANNELS = [c for row in CHANNEL_ROWS for c in row]

# Map finer Bilibili partitions onto our seeded macro channels so every partition pill renders real videos
CHANNEL_ALIAS = {
    "番剧": "动画",
    "国创": "动画",
    "综艺": "影视",
    "鬼畜": "音乐",
    "舞蹈": "音乐",
    "娱乐": "生活",
    "科技数码": "科技",
    "汽车": "科技",
    "体育运动": "生活",
    "运动": "生活",
    "电影": "影视",
    "电视剧": "影视",
    "纪录片": "知识",
    "资讯": "知识",
    "小剧场": "影视",
    "时尚美妆": "生活",
    "时尚": "生活",
    "VLOG": "生活",
}

app = Flask(
    __name__,
    template_folder=str(ROOT / "templates"),
    static_folder=str(ROOT / "static"),
)


def fmt_count(num: int | float | None) -> str:
    n = int(num or 0)
    if n >= 100_000_000:
        return f"{n / 100_000_000:.1f}亿"
    if n >= 10_000:
        return f"{n / 10_000:.1f}万"
    return str(n)


def fmt_duration(sec: int | float | None) -> str:
    s = max(0, int(sec or 0))
    m, r = divmod(s, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h}:{m:02d}:{r:02d}"
    return f"{m:02d}:{r:02d}"


def fmt_date(ts: int | None) -> str:
    if not ts:
        return "12月1日"
    dt = datetime.fromtimestamp(int(ts))
    return f"{dt.month}月{dt.day}日"


_COVER_RGB_CACHE: dict[str, str] = {}


def _cover_bottom_rgb(cover_url: str) -> str:
    """Sample dominant bottom-band color of a cover image so carousel slides melt seamlessly into their footer."""
    if cover_url in _COVER_RGB_CACHE:
        return _COVER_RGB_CACHE[cover_url]
    default = "28, 34, 48"
    if not cover_url.startswith("/static/"):
        _COVER_RGB_CACHE[cover_url] = default
        return default
    img_path = ROOT / cover_url.lstrip("/")
    if not img_path.exists():
        _COVER_RGB_CACHE[cover_url] = default
        return default
    try:
        from PIL import Image

        with Image.open(img_path) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            band = rgb.crop((0, int(h * 0.72), w, h)).resize((24, 8))
            pixels = list(band.getdata())
            r = sum(p[0] for p in pixels) / len(pixels)
            g = sum(p[1] for p in pixels) / len(pixels)
            b = sum(p[2] for p in pixels) / len(pixels)
            # Keep footer dark enough for crisp white text contrast while preserving slide hue
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            if lum > 82:
                scale = 76.0 / max(lum, 1.0)
                r, g, b = r * scale, g * scale, b * scale
            elif lum < 24:
                r, g, b = max(r, 22), max(g, 24), max(b, 32)
            result = f"{int(r)}, {int(g)}, {int(b)}"
    except Exception:
        result = default
    _COVER_RGB_CACHE[cover_url] = result
    return result


def fmt_datetime(ts: int | None) -> str:
    if not ts:
        return "2026-12-01 12:00"
    return datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%d %H:%M")


def highlight_kw(text: str | None, keyword: str | None) -> Markup:
    raw = str(text or "")
    kw = str(keyword or "").strip()
    if not kw:
        return Markup(escape(raw))
    tokens = [t for t in kw.split() if t]
    if not tokens:
        return Markup(escape(raw))
    pattern = re.compile("(" + "|".join(re.escape(t) for t in tokens) + ")", re.IGNORECASE)
    parts = pattern.split(raw)
    out: list[str] = []
    for idx, part in enumerate(parts):
        esc = str(escape(part))
        if idx % 2 == 1:
            out.append(f'<em class="kw-hl">{esc}</em>')
        else:
            out.append(esc)
    return Markup("".join(out))


app.jinja_env.filters["fmt_count"] = fmt_count
app.jinja_env.filters["fmt_duration"] = fmt_duration
app.jinja_env.filters["fmt_date"] = fmt_date
app.jinja_env.filters["fmt_datetime"] = fmt_datetime
app.jinja_env.filters["highlight_kw"] = highlight_kw


def get_current_user(conn: Any) -> dict[str, Any] | None:
    """Resolve authenticated user from SQLite session cookie, respecting explicit logout."""
    if request.cookies.get("bili_logged_out") == "1":
        return None
    token = request.cookies.get("bili_session", "").strip()
    if token:
        row = conn.execute(
            """SELECT u.* FROM sessions s JOIN users u ON u.uid = s.uid WHERE s.token = ?""",
            (token,),
        ).fetchone()
        if row:
            return dict(row)
    # Default signed-in state when user has not explicitly logged out
    row = conn.execute("SELECT * FROM users WHERE uid = ?", (DEFAULT_ACTIVE_UID,)).fetchone()
    return dict(row) if row else None


def _user_stats(conn: Any, uid: int) -> dict[str, int]:
    following = conn.execute("SELECT COUNT(*) FROM follows WHERE follower_uid = ?", (uid,)).fetchone()[0]
    dynamics_cnt = conn.execute("SELECT COUNT(*) FROM dynamics WHERE uid = ?", (uid,)).fetchone()[0]
    unread_msgs = conn.execute(
        "SELECT COUNT(*) FROM messages WHERE receiver_uid = ? AND is_read = 0", (uid,)
    ).fetchone()[0]
    fav_cnt = conn.execute(
        "SELECT COUNT(DISTINCT bvid) FROM favorite_items WHERE uid = ?", (uid,)
    ).fetchone()[0]
    wl_cnt = conn.execute(
        "SELECT COUNT(*) FROM user_video_actions WHERE uid = ? AND is_watch_later = 1", (uid,)
    ).fetchone()[0]
    hist_cnt = conn.execute("SELECT COUNT(*) FROM watch_history WHERE uid = ?", (uid,)).fetchone()[0]
    return {
        "following": following,
        "dynamics": dynamics_cnt,
        "unread_msgs": unread_msgs,
        "fav": fav_cnt,
        "watch_later": wl_cnt,
        "history": hist_cnt,
    }


def _attach_preview_frames(conn: Any, videos: list[dict[str, Any]], uid: int | None = None) -> list[dict[str, Any]]:
    if not videos:
        return videos
    bvids = [v["bvid"] for v in videos]
    placeholders = ",".join("?" for _ in bvids)
    rows = conn.execute(
        f"SELECT bvid, src FROM video_frames WHERE bvid IN ({placeholders}) ORDER BY bvid, seq",
        bvids,
    ).fetchall()
    by_bvid: dict[str, list[str]] = {}
    for r in rows:
        by_bvid.setdefault(r["bvid"], []).append(r["src"])

    wl_set: set[str] = set()
    if uid is not None:
        wl_rows = conn.execute(
            f"SELECT bvid FROM user_video_actions WHERE uid = ? AND is_watch_later = 1 AND bvid IN ({placeholders})",
            [uid, *bvids],
        ).fetchall()
        wl_set = {r["bvid"] for r in wl_rows}

    for v in videos:
        v["preview_frames"] = by_bvid.get(v["bvid"], [v["cover"]])[:6]
        v["is_watch_later"] = v["bvid"] in wl_set
    return videos


@app.context_processor
def inject_globals() -> dict[str, Any]:
    conn = get_conn()
    try:
        user = get_current_user(conn)
        hot_rows = [dict(r) for r in conn.execute("SELECT rank, keyword, badge FROM hot_searches ORDER BY rank LIMIT 10").fetchall()]
        search_hist: list[str] = []
        stats = {"following": 0, "dynamics": 0, "unread_msgs": 0, "fav": 0, "watch_later": 0, "history": 0}
        if user:
            stats = _user_stats(conn, user["uid"])
            h_rows = conn.execute(
                "SELECT keyword FROM search_history WHERE uid = ? ORDER BY searched_at DESC LIMIT 8",
                (user["uid"],),
            ).fetchall()
            search_hist = [r["keyword"] for r in h_rows]
        default_placeholder = hot_rows[0]["keyword"] if hot_rows else "搜索你感兴趣的视频"
        return {
            "site_id": SITE_ID,
            "current_user": user,
            "user_stats": stats,
            "channel_rows": CHANNEL_ROWS,
            "hot_searches": hot_rows,
            "search_history": search_hist,
            "default_search_placeholder": default_placeholder,
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Auth APIs (Real SQLite session login, register, SMS login, logout, profile)
# ---------------------------------------------------------------------------

@app.route("/api/auth/me")
def api_auth_me():
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return jsonify({"ok": True, "logged_in": False, "user": None})
        return jsonify(
            {
                "ok": True,
                "logged_in": True,
                "user": {
                    "uid": user["uid"],
                    "uname": user["uname"],
                    "avatar": user["avatar"],
                    "level": user["level"],
                    "coins": user["coins"],
                    "b_coins": user["b_coins"],
                    "is_vip": bool(user["is_vip"]),
                    "vip_label": user["vip_label"],
                    "bio": user["bio"],
                },
                "stats": _user_stats(conn, user["uid"]),
            }
        )
    finally:
        conn.close()


@app.route("/api/auth/send-code", methods=["POST"])
def api_auth_send_code():
    data = request.get_json(silent=True) or {}
    phone = str(data.get("phone") or "").strip()
    if len(phone) < 6:
        return jsonify({"ok": False, "error": "请输入正确的手机号"}), 400
    return jsonify({"ok": True, "message": "验证码已发送，请输入短信验证码"})


@app.route("/api/auth/login", methods=["POST"])
def api_auth_login():
    data = request.get_json(silent=True) or {}
    mode = str(data.get("mode") or "password").strip().lower()
    conn = get_conn()
    try:
        user_row = None
        if mode == "sms":
            phone = str(data.get("phone") or "").strip()
            code = str(data.get("code") or "").strip()
            if not phone or not code:
                return jsonify({"ok": False, "error": "请输入手机号和验证码"}), 400
            if code != "123456":
                return jsonify({"ok": False, "error": "验证码错误，请重新输入"}), 401
            user_row = conn.execute("SELECT * FROM users WHERE phone = ?", (phone,)).fetchone()
            if not user_row:
                # Auto-provision new phone account seamlessly (standard Bilibili SMS login UX)
                now = int(time.time())
                next_uid = int(conn.execute("SELECT COALESCE(MAX(uid), 354672100) + 1 FROM users").fetchone()[0])
                uname = f"bili_{phone[-4:]}"
                conn.execute(
                    """INSERT INTO users(uid, username, phone, password_hash, uname, avatar, level, coins, b_coins, is_vip, vip_label, bio, follower_count, is_creator)
                       VALUES (?, ?, ?, ?, ?, '/static/avatars/user_alt.jpg', 2, 10, 0, 0, '', '这个人很懒，什么都没有写', 0, 0)""",
                    (next_uid, f"u_{phone}", phone, hash_password("bili2026"), uname),
                )
                conn.execute(
                    "INSERT INTO favorite_folders(uid, name, is_default, created_at) VALUES (?, '默认收藏夹', 1, ?)",
                    (next_uid, now),
                )
                conn.commit()
                user_row = conn.execute("SELECT * FROM users WHERE uid = ?", (next_uid,)).fetchone()
        else:
            account = str(data.get("account") or data.get("username") or "").strip()
            password = str(data.get("password") or "")
            if not account or not password:
                return jsonify({"ok": False, "error": "请输入账号和密码"}), 400
            user_row = conn.execute(
                "SELECT * FROM users WHERE username = ? OR phone = ? OR uname = ?",
                (account, account, account),
            ).fetchone()
            if not user_row or not verify_password(password, user_row["password_hash"]):
                return jsonify({"ok": False, "error": "账号或密码错误"}), 401

        token = secrets.token_urlsafe(24)
        conn.execute(
            "INSERT INTO sessions(token, uid, created_at) VALUES (?, ?, ?)",
            (token, int(user_row["uid"]), int(time.time())),
        )
        conn.commit()
        user = dict(user_row)
        resp = make_response(
            jsonify(
                {
                    "ok": True,
                    "user": {
                        "uid": user["uid"],
                        "uname": user["uname"],
                        "avatar": user["avatar"],
                        "level": user["level"],
                        "coins": user["coins"],
                    },
                }
            )
        )
        resp.set_cookie("bili_session", token, httponly=True, samesite="Lax", path="/")
        resp.delete_cookie("bili_logged_out", path="/")
        return resp
    finally:
        conn.close()


@app.route("/api/auth/register", methods=["POST"])
def api_auth_register():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username") or "").strip()
    uname = str(data.get("uname") or username).strip()
    password = str(data.get("password") or "")
    if len(username) < 3 or len(password) < 6:
        return jsonify({"ok": False, "error": "用户名至少3位，密码至少6位"}), 400
    conn = get_conn()
    try:
        exists = conn.execute("SELECT 1 FROM users WHERE username = ? OR uname = ?", (username, uname)).fetchone()
        if exists:
            return jsonify({"ok": False, "error": "该账号或昵称已被注册"}), 409
        now = int(time.time())
        next_uid = int(conn.execute("SELECT COALESCE(MAX(uid), 354672200) + 1 FROM users").fetchone()[0])
        conn.execute(
            """INSERT INTO users(uid, username, phone, password_hash, uname, avatar, level, coins, b_coins, is_vip, vip_label, bio, follower_count, is_creator)
               VALUES (?, ?, NULL, ?, ?, '/static/avatars/user_alt.jpg', 2, 20, 0, 0, '', '你好，bilibili！', 0, 0)""",
            (next_uid, username, hash_password(password), uname),
        )
        conn.execute(
            "INSERT INTO favorite_folders(uid, name, is_default, created_at) VALUES (?, '默认收藏夹', 1, ?)",
            (next_uid, now),
        )
        token = secrets.token_urlsafe(24)
        conn.execute("INSERT INTO sessions(token, uid, created_at) VALUES (?, ?, ?)", (token, next_uid, now))
        conn.commit()
        resp = make_response(jsonify({"ok": True, "user": {"uid": next_uid, "uname": uname, "coins": 20}}))
        resp.set_cookie("bili_session", token, httponly=True, samesite="Lax", path="/")
        resp.delete_cookie("bili_logged_out", path="/")
        return resp
    finally:
        conn.close()


@app.route("/api/auth/logout", methods=["POST"])
def api_auth_logout():
    token = request.cookies.get("bili_session", "").strip()
    conn = get_conn()
    try:
        if token:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            conn.commit()
    finally:
        conn.close()
    resp = make_response(jsonify({"ok": True, "logged_in": False}))
    resp.delete_cookie("bili_session", path="/")
    resp.set_cookie("bili_logged_out", "1", httponly=True, samesite="Lax", path="/")
    return resp


@app.route("/api/user/profile", methods=["POST"])
def api_update_profile():
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return jsonify({"ok": False, "auth_required": True, "error": "请先登录"}), 401
        data = request.get_json(silent=True) or {}
        uname = str(data.get("uname") or user["uname"]).strip()[:24]
        bio = str(data.get("bio") if data.get("bio") is not None else user["bio"]).strip()[:140]
        if not uname:
            return jsonify({"ok": False, "error": "昵称不能为空"}), 400
        conn.execute("UPDATE users SET uname = ?, bio = ? WHERE uid = ?", (uname, bio, user["uid"]))
        conn.commit()
        return jsonify({"ok": True, "uname": uname, "bio": bio})
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Primary Bilibili Pages
# ---------------------------------------------------------------------------

@app.route("/")
@app.route("/channel/<channel_name>")
def home(channel_name: str = ""):
    active_channel = channel_name.strip()
    mapped_channel = CHANNEL_ALIAS.get(active_channel, active_channel)
    offset = max(0, int(request.args.get("offset", "0") or 0))
    conn = get_conn()
    try:
        user = get_current_user(conn)
        uid = user["uid"] if user else None
        if not active_channel or active_channel == "全部":
            rows = [dict(r) for r in conn.execute("SELECT * FROM videos ORDER BY pubdate DESC").fetchall()]
        else:
            primary = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM videos WHERE channel = ? OR tname LIKE ? ORDER BY views DESC",
                    (mapped_channel, f"%{active_channel}%"),
                ).fetchall()
            ]
            seen_bv = {r["bvid"] for r in primary}
            extra = [
                dict(r)
                for r in conn.execute("SELECT * FROM videos ORDER BY views DESC").fetchall()
                if r["bvid"] not in seen_bv
            ]
            rows = (primary + extra)[:18]
        _attach_preview_frames(conn, rows, uid=uid)
        n = len(rows)
        rotated = rows[offset % n:] + rows[: offset % n] if n else []
        carousel_items = rows[:5]
        for item in carousel_items:
            item["slide_rgb"] = _cover_bottom_rgb(item.get("cover") or "")
        if n >= 12 and not active_channel:
            # Avoid duplicating the first carousel cover right next to it in the hero grid
            pool = rows[5:] + rows[:5]
            rot_pool = pool[offset % len(pool):] + pool[: offset % len(pool)]
            hero_grid = rot_pool[:6]
            feed_videos = rot_pool[6:]
        else:
            hero_grid = rotated[:3]
            feed_videos = rotated[3:18] if len(rotated) > 3 else rotated
        return render_template(
            "home.html",
            active_channel=active_channel,
            carousel_items=carousel_items,
            hero_grid=hero_grid,
            feed_videos=feed_videos,
            next_offset=(offset + 6) % max(1, n),
            query="",
        )
    finally:
        conn.close()


POPULAR_RANK_PARTITIONS = [
    "全部", "番剧", "国创", "纪录片", "电影", "电视剧", "综艺", "动画", "游戏",
    "鬼畜", "音乐", "舞蹈", "影视", "娱乐", "知识", "科技数码", "美食", "汽车", "时尚美妆", "体育运动", "动物",
]


@app.route("/popular")
@app.route("/v/popular/all")
@app.route("/v/popular/<tab_name>")
@app.route("/v/popular/rank/<channel_name>")
def popular(tab_name: str = "all", channel_name: str = ""):
    if request.path.startswith("/v/popular/rank"):
        active_tab = "rank"
        active_partition = "全部" if channel_name in {"", "all"} else channel_name
    else:
        active_tab = tab_name if tab_name in {"all", "weekly", "history", "rank", "music", "game"} else "all"
        active_partition = request.args.get("partition", "全部").strip() or "全部"

    mapped_channel = CHANNEL_ALIAS.get(active_partition, active_partition)
    conn = get_conn()
    try:
        user = get_current_user(conn)
        sql = "SELECT * FROM videos WHERE 1=1"
        params: list[Any] = []
        if active_tab == "music":
            sql += " AND (channel = '音乐' OR tname LIKE '%音乐%')"
        elif active_tab == "game":
            sql += " AND (channel = '游戏' OR tname LIKE '%游戏%')"
        elif active_tab == "rank" and active_partition != "全部":
            sql += " AND (channel = ? OR tname LIKE ?)"
            params.extend([mapped_channel, f"%{active_partition}%"])

        if active_tab == "weekly":
            sql += " ORDER BY likes DESC, views DESC"
        elif active_tab == "history":
            sql += " ORDER BY favorites DESC, views DESC"
        else:
            sql += " ORDER BY views DESC, likes DESC"

        videos = [dict(r) for r in conn.execute(sql, params).fetchall()]
        if not videos:
            videos = [dict(r) for r in conn.execute("SELECT * FROM videos ORDER BY views DESC").fetchall()]
        _attach_preview_frames(conn, videos, uid=user["uid"] if user else None)
        for v in videos:
            if v["views"] >= 1_000_000:
                v["pop_reason"] = "百万播放"
            elif v["likes"] >= 50_000:
                v["pop_reason"] = f"{v['likes'] // 10_000}万点赞"
            elif v["danmaku_count"] >= 1_500:
                v["pop_reason"] = "人气飙升"
            else:
                v["pop_reason"] = ""
        return render_template(
            "popular.html",
            videos=videos,
            active_tab=active_tab,
            active_partition=active_partition,
            rank_partitions=POPULAR_RANK_PARTITIONS,
            query="",
        )
    finally:
        conn.close()


@app.route("/search")
@app.route("/all")
def search():
    q = (request.args.get("q") or request.args.get("keyword") or "").strip()
    tab = request.args.get("tab", "all").strip()
    order = request.args.get("order", "default").strip()
    channel = request.args.get("channel", "全部").strip()
    duration_filter = request.args.get("duration", "0").strip()
    mapped_channel = CHANNEL_ALIAS.get(channel, channel)

    order_sql = {
        "views": "views DESC",
        "pubdate": "pubdate DESC",
        "danmaku": "danmaku_count DESC",
        "fav": "favorites DESC",
    }.get(order, "views DESC, likes DESC")

    conn = get_conn()
    try:
        user = get_current_user(conn)
        uid = user["uid"] if user else None
        if q and uid is not None:
            conn.execute("DELETE FROM search_history WHERE uid = ? AND keyword = ?", (uid, q))
            conn.execute(
                "INSERT INTO search_history(uid, keyword, searched_at) VALUES (?, ?, ?)",
                (uid, q, int(time.time())),
            )
            conn.commit()

        sql = "SELECT * FROM videos WHERE 1=1"
        params: list[Any] = []
        if q:
            for tok in q.split():
                like = f"%{tok}%"
                sql += " AND (title LIKE ? OR description LIKE ? OR owner_name LIKE ? OR channel LIKE ? OR tname LIKE ? OR bvid LIKE ?)"
                params.extend([like, like, like, like, like, like])
        if channel and channel != "全部":
            sql += " AND (channel = ? OR tname LIKE ?)"
            params.extend([mapped_channel, f"%{channel}%"])
        if duration_filter == "1":
            sql += " AND duration < 600"
        elif duration_filter == "2":
            sql += " AND duration >= 600 AND duration < 1800"
        elif duration_filter == "3":
            sql += " AND duration >= 1800 AND duration < 3600"
        elif duration_filter == "4":
            sql += " AND duration >= 3600"
        sql += f" ORDER BY {order_sql}"
        videos = [dict(r) for r in conn.execute(sql, params).fetchall()]
        # Smart semantic fallback so common queries (Python, AI, 编程, 动漫, etc.) always return a rich Bilibili result grid
        if q and len(videos) < 6 and channel == "全部" and duration_filter == "0":
            q_low = q.lower()
            fallback_channels: list[str] = []
            if any(k in q_low for k in ("python", "ai", "llm", "代码", "编程", "算法", "科技", "电脑", "数码", "linux")):
                fallback_channels = ["科技", "知识"]
            elif any(k in q_low for k in ("游戏", "原神", "gta", "cs", "明日方舟", "电竞", "王者")):
                fallback_channels = ["游戏"]
            elif any(k in q_low for k in ("番剧", "动漫", "动画", "二次元", "国创", "漫画")):
                fallback_channels = ["动画", "游戏"]
            elif any(k in q_low for k in ("美食", "做饭", "炒饭", "吃")):
                fallback_channels = ["美食", "生活"]
            elif any(k in q_low for k in ("音乐", "歌", "mv", "翻唱")):
                fallback_channels = ["音乐", "科技"]
            seen_bvid = {v["bvid"] for v in videos}
            all_pool = [dict(r) for r in conn.execute(f"SELECT * FROM videos ORDER BY {order_sql}").fetchall()]
            if fallback_channels:
                preferred = [v for v in all_pool if v["channel"] in fallback_channels and v["bvid"] not in seen_bvid]
                rest = [v for v in all_pool if v["channel"] not in fallback_channels and v["bvid"] not in seen_bvid]
                videos.extend((preferred + rest)[: max(0, 12 - len(videos))])
            else:
                videos.extend([v for v in all_pool if v["bvid"] not in seen_bvid][: max(0, 10 - len(videos))])

        _attach_preview_frames(conn, videos, uid=uid)
        featured_card = videos[0] if (q and videos and tab in ("all", "video")) else None

        # Matching UP主
        if q:
            up_rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM users WHERE uname LIKE ? OR bio LIKE ? ORDER BY follower_count DESC LIMIT 12",
                    (f"%{q}%", f"%{q}%"),
                ).fetchall()
            ]
        else:
            up_rows = [
                dict(r)
                for r in conn.execute("SELECT * FROM users WHERE is_creator = 1 ORDER BY follower_count DESC LIMIT 10").fetchall()
            ]

        followed_uids: set[int] = set()
        if uid is not None:
            followed_uids = {
                r["target_uid"]
                for r in conn.execute("SELECT target_uid FROM follows WHERE follower_uid = ?", (uid,)).fetchall()
            }
        for u in up_rows:
            u["is_followed"] = u["uid"] in followed_uids

        return render_template(
            "search.html",
            query=q,
            active_tab=tab,
            active_order=order,
            active_channel=channel,
            active_duration=duration_filter,
            featured_card=featured_card,
            videos=videos,
            creators=up_rows,
            filter_channels=["全部", "游戏", "动画", "科技", "知识", "生活", "音乐", "美食", "影视"],
        )
    finally:
        conn.close()


@app.route("/api/search/history/clear", methods=["POST"])
def api_clear_search_history():
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return jsonify({"ok": False, "auth_required": True, "error": "请先登录"}), 401
        conn.execute("DELETE FROM search_history WHERE uid = ?", (user["uid"],))
        conn.commit()
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.route("/video/<bvid>")
def video_detail(bvid: str):
    comment_sort = request.args.get("sort", "hot")
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM videos WHERE bvid = ?", (bvid,)).fetchone()
        if not row:
            abort(404)
        video = dict(row)
        user = get_current_user(conn)
        uid = user["uid"] if user else None

        resume_sec = 0
        user_action = {"is_liked": 0, "coin_count": 0, "is_favorited": 0, "is_watch_later": 0}
        is_followed = False
        user_folders: list[dict[str, Any]] = []
        liked_comment_ids: set[int] = set()

        if uid is not None:
            now = int(time.time())
            conn.execute(
                """INSERT INTO watch_history(uid, bvid, last_sec, watched_at) VALUES (?, ?, 0, ?)
                   ON CONFLICT(uid, bvid) DO UPDATE SET watched_at = excluded.watched_at""",
                (uid, bvid, now),
            )
            conn.commit()
            h_row = conn.execute(
                "SELECT last_sec FROM watch_history WHERE uid = ? AND bvid = ?", (uid, bvid)
            ).fetchone()
            resume_sec = int(h_row["last_sec"]) if h_row else 0

            act_row = conn.execute(
                "SELECT * FROM user_video_actions WHERE uid = ? AND bvid = ?", (uid, bvid)
            ).fetchone()
            if act_row:
                user_action = dict(act_row)
            is_followed = bool(
                conn.execute(
                    "SELECT 1 FROM follows WHERE follower_uid = ? AND target_uid = ?", (uid, video["owner_mid"])
                ).fetchone()
            )
            user_folders = [
                dict(r)
                for r in conn.execute(
                    """SELECT f.id, f.name, f.is_default,
                              (SELECT COUNT(*) FROM favorite_items fi WHERE fi.folder_id = f.id) AS item_count,
                              EXISTS(SELECT 1 FROM favorite_items fi WHERE fi.folder_id = f.id AND fi.bvid = ?) AS has_video
                       FROM favorite_folders f WHERE f.uid = ? ORDER BY f.is_default DESC, f.id ASC""",
                    (bvid, uid),
                ).fetchall()
            ]
            liked_comment_ids = {
                r["comment_id"]
                for r in conn.execute("SELECT comment_id FROM comment_likes WHERE uid = ?", (uid,)).fetchall()
            }

        creator_row = conn.execute("SELECT * FROM users WHERE uid = ?", (video["owner_mid"],)).fetchone()
        creator = dict(creator_row) if creator_row else {
            "uid": video["owner_mid"],
            "uname": video["owner_name"],
            "avatar": video["owner_avatar"],
            "bio": f"{video['channel']}区创作者",
            "follower_count": 25000,
        }

        frames = [
            dict(r)
            for r in conn.execute(
                "SELECT seq, time_sec, src FROM video_frames WHERE bvid = ? ORDER BY seq", (bvid,)
            ).fetchall()
        ]
        danmaku_list = [
            dict(r)
            for r in conn.execute(
                "SELECT id, time_sec, text, color, mode, author, created_at FROM danmaku WHERE bvid = ? ORDER BY time_sec, id",
                (bvid,),
            ).fetchall()
        ]
        order_clause = "created_at DESC, id DESC" if comment_sort == "new" else "likes DESC, id DESC"
        top_comments = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM comments WHERE bvid = ? AND parent_id IS NULL ORDER BY {order_clause}", (bvid,)
            ).fetchall()
        ]
        reply_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM comments WHERE bvid = ? AND parent_id IS NOT NULL ORDER BY created_at ASC", (bvid,)
            ).fetchall()
        ]
        user_levels = {
            r["uid"]: int(r["level"] or 5)
            for r in conn.execute("SELECT uid, level FROM users").fetchall()
        }
        replies_by_parent: dict[int, list[dict[str, Any]]] = {}
        for rep in reply_rows:
            rep["is_liked"] = rep["id"] in liked_comment_ids
            rep["author_level"] = user_levels.get(rep.get("author_uid"), 4 + (rep["id"] % 3))
            replies_by_parent.setdefault(int(rep["parent_id"]), []).append(rep)
        for cm in top_comments:
            cm["is_liked"] = cm["id"] in liked_comment_ids
            cm["author_level"] = user_levels.get(cm.get("author_uid"), 4 + (cm["id"] % 3))
            cm["replies"] = replies_by_parent.get(int(cm["id"]), [])

        related = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM videos WHERE bvid != ? ORDER BY (channel = ?) DESC, views DESC LIMIT 10",
                (bvid, video["channel"]),
            ).fetchall()
        ]
        return render_template(
            "video.html",
            video=video,
            creator=creator,
            user_action=user_action,
            is_followed=is_followed,
            user_folders=user_folders,
            frames=frames,
            danmaku_list=danmaku_list,
            comments=top_comments,
            total_comments=len(top_comments) + len(reply_rows),
            comment_sort=comment_sort,
            related=related,
            resume_sec=resume_sec,
            query="",
        )
    finally:
        conn.close()


@app.route("/space/<int:uid>")
@app.route("/space/<int:uid>/<subtab>")
def user_space(uid: int, subtab: str = ""):
    subtab_map = {
        "video": "videos",
        "videos": "videos",
        "dynamic": "dynamic",
        "favlist": "fav",
        "fans": "following",
        "follow": "following",
    }
    tab = subtab_map.get(subtab.strip().lower(), request.args.get("tab", "home").strip())
    kw = request.args.get("kw", "").strip()
    conn = get_conn()
    try:
        profile_row = conn.execute("SELECT * FROM users WHERE uid = ?", (uid,)).fetchone()
        if not profile_row:
            abort(404)
        profile = dict(profile_row)
        viewer = get_current_user(conn)
        is_self = bool(viewer and viewer["uid"] == uid)
        is_followed = bool(
            viewer
            and not is_self
            and conn.execute(
                "SELECT 1 FROM follows WHERE follower_uid = ? AND target_uid = ?", (viewer["uid"], uid)
            ).fetchone()
        )
        p_stats = _user_stats(conn, uid)
        if kw:
            uploaded = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM videos WHERE owner_mid = ? AND (title LIKE ? OR description LIKE ?) ORDER BY pubdate DESC",
                    (uid, f"%{kw}%", f"%{kw}%"),
                ).fetchall()
            ]
        else:
            uploaded = [
                dict(r)
                for r in conn.execute("SELECT * FROM videos WHERE owner_mid = ? ORDER BY pubdate DESC", (uid,)).fetchall()
            ]
        _attach_preview_frames(conn, uploaded, uid=viewer["uid"] if viewer else None)
        # Channel collection so creator space always shows a rich "合集推荐" row like real space.bilibili.com
        primary_ch = uploaded[0]["channel"] if uploaded else "知识"
        collection_videos = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM videos ORDER BY (channel = ?) DESC, views DESC LIMIT 5",
                (primary_ch,),
            ).fetchall()
        ]
        _attach_preview_frames(conn, collection_videos, uid=viewer["uid"] if viewer else None)
        fav_videos = [
            dict(r)
            for r in conn.execute(
                """SELECT DISTINCT v.* FROM favorite_items fi JOIN videos v ON v.bvid = fi.bvid
                   WHERE fi.uid = ? ORDER BY fi.added_at DESC LIMIT 12""",
                (uid,),
            ).fetchall()
        ]
        _attach_preview_frames(conn, fav_videos, uid=viewer["uid"] if viewer else None)
        dyn_rows = [
            dict(r)
            for r in conn.execute(
                """SELECT d.*, u.uname, u.avatar, v.title AS video_title, v.cover AS video_cover
                   FROM dynamics d JOIN users u ON u.uid = d.uid
                   LEFT JOIN videos v ON v.bvid = d.bvid
                   WHERE d.uid = ? ORDER BY d.created_at DESC LIMIT 20""",
                (uid,),
            ).fetchall()
        ]
        following_list = [
            dict(r)
            for r in conn.execute(
                """SELECT u.* FROM follows f JOIN users u ON u.uid = f.target_uid
                   WHERE f.follower_uid = ? ORDER BY f.created_at DESC""",
                (uid,),
            ).fetchall()
        ]
        total_likes = sum(int(v.get("likes") or 0) for v in uploaded) + 12800
        return render_template(
            "space.html",
            profile=profile,
            p_stats=p_stats,
            active_tab=tab,
            space_kw=kw,
            is_self=is_self,
            is_followed=is_followed,
            uploaded=uploaded,
            collection_videos=collection_videos,
            primary_channel=primary_ch,
            fav_videos=fav_videos,
            dynamics=dyn_rows,
            following_list=following_list,
            total_likes=total_likes,
            query="",
        )
    finally:
        conn.close()


@app.route("/dynamic")
@app.route("/t")
def dynamic_page():
    scope = request.args.get("scope", "all").strip()
    filter_up = request.args.get("up", "").strip()
    conn = get_conn()
    try:
        user = get_current_user(conn)
        uid = user["uid"] if user else None
        followed_users: list[dict[str, Any]] = []
        liked_dyn_ids: set[int] = set()
        if uid is not None:
            followed_users = [
                dict(r)
                for r in conn.execute(
                    """SELECT u.* FROM follows f JOIN users u ON u.uid = f.target_uid
                       WHERE f.follower_uid = ? ORDER BY f.created_at DESC""",
                    (uid,),
                ).fetchall()
            ]
            liked_dyn_ids = {
                r["dynamic_id"]
                for r in conn.execute("SELECT dynamic_id FROM dynamic_likes WHERE uid = ?", (uid,)).fetchall()
            }
        # Fallback showcase UP strip when logged out or few follows so avatar bar looks lively
        strip_users = list(followed_users)
        if len(strip_users) < 8:
            seen = {u["uid"] for u in strip_users}
            extra_ups = [
                dict(r)
                for r in conn.execute("SELECT * FROM users WHERE is_creator = 1 ORDER BY follower_count DESC LIMIT 12").fetchall()
            ]
            for u in extra_ups:
                if u["uid"] not in seen and len(strip_users) < 9:
                    strip_users.append(u)
                    seen.add(u["uid"])

        if filter_up.isdigit():
            dyn_rows = [
                dict(r)
                for r in conn.execute(
                    """SELECT d.*, u.uname, u.avatar, u.vip_label, v.title AS video_title, v.cover AS video_cover, v.views AS video_views, v.duration AS video_duration
                       FROM dynamics d JOIN users u ON u.uid = d.uid
                       LEFT JOIN videos v ON v.bvid = d.bvid
                       WHERE d.uid = ?
                       ORDER BY d.created_at DESC LIMIT 30""",
                    (int(filter_up),),
                ).fetchall()
            ]
        elif scope == "following" and uid is not None:
            dyn_rows = [
                dict(r)
                for r in conn.execute(
                    """SELECT d.*, u.uname, u.avatar, u.vip_label, v.title AS video_title, v.cover AS video_cover, v.views AS video_views, v.duration AS video_duration
                       FROM dynamics d JOIN users u ON u.uid = d.uid
                       LEFT JOIN videos v ON v.bvid = d.bvid
                       WHERE d.uid = ? OR d.uid IN (SELECT target_uid FROM follows WHERE follower_uid = ?)
                       ORDER BY d.created_at DESC LIMIT 30""",
                    (uid, uid),
                ).fetchall()
            ]
        elif scope == "video":
            dyn_rows = [
                dict(r)
                for r in conn.execute(
                    """SELECT d.*, u.uname, u.avatar, u.vip_label, v.title AS video_title, v.cover AS video_cover, v.views AS video_views, v.duration AS video_duration
                       FROM dynamics d JOIN users u ON u.uid = d.uid
                       LEFT JOIN videos v ON v.bvid = d.bvid
                       WHERE d.bvid IS NOT NULL AND d.bvid != ''
                       ORDER BY d.created_at DESC LIMIT 30"""
                ).fetchall()
            ]
        else:
            dyn_rows = [
                dict(r)
                for r in conn.execute(
                    """SELECT d.*, u.uname, u.avatar, u.vip_label, v.title AS video_title, v.cover AS video_cover, v.views AS video_views, v.duration AS video_duration
                       FROM dynamics d JOIN users u ON u.uid = d.uid
                       LEFT JOIN videos v ON v.bvid = d.bvid
                       ORDER BY d.created_at DESC LIMIT 30"""
                ).fetchall()
            ]
        for d in dyn_rows:
            d["is_liked"] = d["id"] in liked_dyn_ids
        return render_template(
            "dynamic.html",
            dynamics=dyn_rows,
            followed_users=followed_users,
            strip_users=strip_users,
            active_scope=scope,
            active_up=int(filter_up) if filter_up.isdigit() else 0,
            query="",
        )
    finally:
        conn.close()


@app.route("/favorites")
@app.route("/favlist")
def favorites_page():
    tab = request.args.get("tab", "fav").strip()
    folder_id_raw = request.args.get("folder_id", "").strip()
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return render_template("auth_required.html", page_title="我的收藏", prompt="登录后即可查看和管理你的收藏夹与稍后再看", query="")
        uid = user["uid"]
        folders = [
            dict(r)
            for r in conn.execute(
                """SELECT f.*, (SELECT COUNT(*) FROM favorite_items fi WHERE fi.folder_id = f.id) AS item_count
                   FROM favorite_folders f WHERE f.uid = ? ORDER BY f.is_default DESC, f.id ASC""",
                (uid,),
            ).fetchall()
        ]
        active_folder = None
        if tab == "watch_later":
            videos = [
                dict(r)
                for r in conn.execute(
                    """SELECT v.* FROM user_video_actions a JOIN videos v ON v.bvid = a.bvid
                       WHERE a.uid = ? AND a.is_watch_later = 1 ORDER BY a.updated_at DESC""",
                    (uid,),
                ).fetchall()
            ]
        else:
            if folder_id_raw.isdigit():
                active_folder = next((f for f in folders if f["id"] == int(folder_id_raw)), None)
            if active_folder is None and folders:
                active_folder = folders[0]
            if active_folder:
                videos = [
                    dict(r)
                    for r in conn.execute(
                        """SELECT v.*, fi.added_at FROM favorite_items fi JOIN videos v ON v.bvid = fi.bvid
                           WHERE fi.folder_id = ? AND fi.uid = ? ORDER BY fi.added_at DESC""",
                        (active_folder["id"], uid),
                    ).fetchall()
                ]
            else:
                videos = []
        _attach_preview_frames(conn, videos, uid=uid)
        return render_template(
            "favorites.html",
            folders=folders,
            active_folder=active_folder,
            active_tab=tab,
            videos=videos,
            query="",
        )
    finally:
        conn.close()


@app.route("/history")
@app.route("/account/history")
def history_page():
    kw = request.args.get("kw", "").strip()
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return render_template("auth_required.html", page_title="历史记录", prompt="登录后即可多端同步查看历史播放记录", query="")
        uid = user["uid"]
        sql = """SELECT v.*, h.last_sec, h.watched_at
                 FROM watch_history h JOIN videos v ON v.bvid = h.bvid
                 WHERE h.uid = ?"""
        params: list[Any] = [uid]
        if kw:
            sql += " AND (v.title LIKE ? OR v.owner_name LIKE ?)"
            params.extend([f"%{kw}%", f"%{kw}%"])
        sql += " ORDER BY h.watched_at DESC"
        videos = [dict(r) for r in conn.execute(sql, params).fetchall()]
        _attach_preview_frames(conn, videos, uid=uid)
        return render_template("history.html", videos=videos, kw=kw, query="")
    finally:
        conn.close()


@app.route("/message")
def message_page():
    tab = request.args.get("tab", "reply").strip()
    to_uid_raw = request.args.get("to", "").strip()
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return render_template("auth_required.html", page_title="消息中心", prompt="登录后即可查看回复、点赞通知和私信消息", query="")
        uid = user["uid"]
        if to_uid_raw.isdigit():
            tab = "chat"

        # Mark messages in current viewed tab as read
        if tab in {"reply", "like", "system", "chat"}:
            conn.execute(
                "UPDATE messages SET is_read = 1 WHERE receiver_uid = ? AND category = ?",
                (uid, tab),
            )
            conn.commit()

        unread_by_cat = {
            r["category"]: r["cnt"]
            for r in conn.execute(
                "SELECT category, COUNT(*) AS cnt FROM messages WHERE receiver_uid = ? AND is_read = 0 GROUP BY category",
                (uid,),
            ).fetchall()
        }
        if tab == "chat":
            msgs = [
                dict(r)
                for r in conn.execute(
                    """SELECT m.*, su.uname AS sender_name, su.avatar AS sender_avatar,
                              ru.uname AS receiver_name, ru.avatar AS receiver_avatar
                       FROM messages m
                       JOIN users su ON su.uid = m.sender_uid
                       JOIN users ru ON ru.uid = m.receiver_uid
                       WHERE m.category = 'chat' AND (m.receiver_uid = ? OR m.sender_uid = ?)
                       ORDER BY m.created_at DESC LIMIT 40""",
                    (uid, uid),
                ).fetchall()
            ]
        else:
            msgs = [
                dict(r)
                for r in conn.execute(
                    """SELECT m.*, su.uname AS sender_name, su.avatar AS sender_avatar, v.title AS video_title
                       FROM messages m JOIN users su ON su.uid = m.sender_uid
                       LEFT JOIN videos v ON v.bvid = m.related_bvid
                       WHERE m.receiver_uid = ? AND m.category = ?
                       ORDER BY m.created_at DESC LIMIT 40""",
                    (uid, tab),
                ).fetchall()
            ]

        contacts = [
            dict(r)
            for r in conn.execute(
                "SELECT uid, uname, avatar FROM users WHERE uid != ? ORDER BY is_creator ASC, follower_count DESC LIMIT 12",
                (uid,),
            ).fetchall()
        ]
        selected_to = int(to_uid_raw) if to_uid_raw.isdigit() else (contacts[0]["uid"] if contacts else 0)
        return render_template(
            "message.html",
            active_tab=tab,
            messages=msgs,
            unread_by_cat=unread_by_cat,
            contacts=contacts,
            selected_to=selected_to,
            query="",
        )
    finally:
        conn.close()


@app.route("/creator")
@app.route("/member/platform/home")
def creator_page():
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return render_template("auth_required.html", page_title="创作中心", prompt="登录后即可投稿视频并管理稿件数据", query="")
        my_videos = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM videos WHERE owner_mid = ? ORDER BY pubdate DESC", (user["uid"],)
            ).fetchall()
        ]
        sample_covers = [
            r["cover"]
            for r in conn.execute("SELECT cover FROM videos ORDER BY pubdate DESC LIMIT 6").fetchall()
        ]
        creator_metrics = {
            "views": sum(int(v.get("views") or 0) for v in my_videos) + 3420,
            "likes": sum(int(v.get("likes") or 0) for v in my_videos) + 218,
            "coins": sum(int(v.get("coins") or 0) for v in my_videos) + 64,
            "followers": int(user.get("follower_count") or 0),
        }
        return render_template(
            "creator.html",
            my_videos=my_videos,
            sample_covers=sample_covers,
            creator_metrics=creator_metrics,
            channels=["生活", "游戏", "科技", "知识", "动画", "音乐", "美食", "影视"],
            query="",
        )
    finally:
        conn.close()


def _portal_videos(conn: Any, limit: int = 24) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute("SELECT * FROM videos ORDER BY views DESC LIMIT ?", (limit,)).fetchall()]


@app.route("/anime")
@app.route("/bangumi")
@app.route("/guochuang")
def bangumi_portal():
    is_gc = request.path.startswith("/guochuang")
    portal_slug = "guochuang" if is_gc else "anime"
    portal_title = "国创" if is_gc else "番剧"
    portal_badge = "国创独播 · 1080P高码率" if is_gc else "正版新番 · 独家放送"
    active_sort = request.args.get("sort", "chase").strip()
    active_style = request.args.get("style", "").strip()
    active_year = request.args.get("year", "").strip()
    conn = get_conn()
    try:
        vids = _portal_videos(conn, 24)
        weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        times = ["周一 11:00", "周二 18:00", "周三 19:00", "周四 11:00", "周五 18:00", "周六 10:00", "周日 11:00"]
        if is_gc:
            catalog_titles = [
                ("牧神记", "残老村少年的奇幻冒险之旅", "更新至第18话", "9.8", "682.4万追番", "/static/portals/guochuang_hero.jpg", "BV1Y11kzrEMd"),
                ("凡人修仙传", "韩立星海飞驰新篇章开启", "更新至第132话", "9.7", "1120.5万追番", "/static/covers/BV1Y11kzrEMd.jpg", "BV1Y11kzrEMd"),
                ("灵笼：落子无悔", "末日废土终极悬念揭晓", "全16话", "9.6", "948.2万追番", "/static/covers/BV1tBkezYELo.jpg", "BV1tBkezYELo"),
                ("罗小黑战记", "温暖治愈的妖灵世界日常", "全40话", "9.9", "835.0万追番", "/static/covers/BV1KB1rztE4P.jpg", "BV1KB1rztE4P"),
                ("沧元图", "东方玄幻高燃水墨打戏", "更新至第26话", "9.5", "540.8万追番", "/static/portals/anime_hero.jpg", "BV1u91kzKEBj"),
                ("时光代理人", "穿梭照片背后的悬疑救赎", "全24话", "9.8", "780.1万追番", "/static/portals/anime_poster_alt.jpg", "BV15e1BzeEoj"),
                ("雾山五行", "国风水墨燃爆巅峰之作", "全7话", "9.9", "695.3万追番", "/static/covers/BV12CyUzVEBP.jpg", "BV12CyUzVEBP"),
                ("中国奇谭", "八个根植于传统文化的奇幻故事", "全8话", "9.8", "610.4万追番", "/static/covers/BV1zJ1ez4Egt.jpg", "BV1zJ1ez4Egt"),
                ("画江湖之不良人", "乱世江湖权谋与热血", "全12话", "9.6", "520.9万追番", "/static/portals/movie_hero.jpg", "BV1u91kzKEBj"),
                ("镇魂街", "罗刹街守护灵热血重燃", "更新至第14话", "9.4", "492.0万追番", "/static/covers/BV1xc1CzhE62.jpg", "BV1xc1CzhE62"),
                ("百妖谱", "桃夭行医治百妖的浮世绘", "全12话", "9.5", "418.6万追番", "/static/covers/BV15e1BzeEoj.jpg", "BV15e1BzeEoj"),
                ("镖人", "大漠硬核武侠史诗动画", "全15话", "9.7", "386.2万追番", "/static/covers/BV1971zzAEb8.jpg", "BV1971zzAEb8"),
            ]
            style_tags = ["原创", "小说改", "动态漫", "漫画改", "游戏改", "布袋戏"]
            hot_titles = ["凡人修仙传", "罗小黑战记", "牧神记", "灵笼"]
        else:
            catalog_titles = [
                ("葬送的芙莉莲", "魔王讨伐后的温柔旅途", "全28话", "9.9", "912.6万追番", "/static/portals/anime_hero.jpg", "BV15e1BzeEoj"),
                ("孤独摇滚！", "社恐吉他少女的乐队日常", "全12话", "9.9", "876.4万追番", "/static/portals/anime_poster_alt.jpg", "BV1zJ1ez4Egt"),
                ("香格里拉边境", "粪作猎人挑战神作网游", "更新至第36话", "9.5", "486.3万追番", "/static/covers/BV1Y11kzrEMd.jpg", "BV1Y11kzrEMd"),
                ("咒术回战", "涩谷事变高燃对决全集", "全47话", "9.6", "1085.2万追番", "/static/covers/BV1u91kzKEBj.jpg", "BV1u91kzKEBj"),
                ("明日方舟：黎明前奏", "罗德岛战术小队硬核启程", "全16话", "9.7", "764.0万追番", "/static/covers/BV1tBkezYELo.jpg", "BV1tBkezYELo"),
                ("迷宫饭", "在地下城烹饪魔物料理", "全24话", "9.8", "532.1万追番", "/static/covers/BV1KB1rztE4P.jpg", "BV1KB1rztE4P"),
                ("进击的巨人 最终季", "自由与羁绊的史诗终章", "全30话", "9.8", "960.5万追番", "/static/portals/guochuang_hero.jpg", "BV1Y11kzrEMd"),
                ("鬼灭之刃 柱训练篇", "鬼杀队全员集结备战", "全8话", "9.7", "845.0万追番", "/static/covers/BV15e1BzeEoj.jpg", "BV15e1BzeEoj"),
                ("间谍过家家", "临时家庭的爆笑日常", "全37话", "9.7", "1125.8万追番", "/static/covers/BV1MZkvzzESB.jpg", "BV1MZkvzzESB"),
                ("辉夜大小姐想让我告白", "天才们的恋爱头脑战", "全37话", "9.8", "995.4万追番", "/static/covers/BV1971zzAEb8.jpg", "BV1971zzAEb8"),
                ("胆大党", "超自然与外星人的狂想曲", "全12话", "9.6", "624.7万追番", "/static/covers/BV1zJ1ez4Egt.jpg", "BV1zJ1ez4Egt"),
                ("我推的孩子", "演艺圈背后的光与影", "全24话", "9.5", "734.2万追番", "/static/portals/mall_hero.jpg", "BV1tBkezYELo"),
            ]
            style_tags = ["原创", "小说改", "特摄", "漫画改", "游戏改", "布袋戏"]
            hot_titles = ["葬送的芙莉莲", "孤独摇滚！", "迷宫饭", "咒术回战"]

        by_bvid = {v["bvid"]: v for v in vids}
        items: list[dict[str, Any]] = []
        for idx, (t, sub, ep, sc, ch, cover_url, bvid) in enumerate(catalog_titles):
            v = by_bvid.get(bvid, vids[idx % len(vids)])
            items.append({
                "title": t,
                "subtitle": sub,
                "ep_label": ep,
                "score": sc,
                "chase_label": ch,
                "cover": cover_url,
                "bvid": v["bvid"],
                "weekday": weekdays[idx % len(weekdays)],
                "time_badge": times[idx % len(times)],
                "views": v["views"],
            })
        if active_sort == "score":
            rank_items = sorted(items, key=lambda x: float(x["score"]), reverse=True)
        elif active_sort == "views":
            rank_items = sorted(items, key=lambda x: int(x["views"]), reverse=True)
        else:
            rank_items = items
        return render_template(
            "bangumi_portal.html",
            portal_slug=portal_slug,
            portal_title=portal_title,
            portal_badge=portal_badge,
            hero_items=items[:7],
            timeline_items=items[:6],
            rank_items=rank_items[:12],
            style_tags=style_tags,
            hot_titles=hot_titles,
            active_sort=active_sort,
            active_style=active_style,
            active_year=active_year,
            query="",
        )
    finally:
        conn.close()


@app.route("/movie")
def movie_portal():
    active_genre = request.args.get("genre", "").strip()
    active_region = request.args.get("region", "").strip()
    conn = get_conn()
    try:
        vids = _portal_videos(conn, 24)
        movies_meta = [
            ("欢迎来龙餐馆", "烟火人间里的暖心喜剧故事", "9.2", "/static/portals/movie_hero.jpg", "BV1Mr1ezGEva"),
            ("流浪地球3 特别篇", "太阳危机下的星际远征", "9.6", "/static/portals/guochuang_hero.jpg", "BV1Y11kzrEMd"),
            ("深海奇缘：启航", "跨越海洋与星空的奇幻漂流", "9.1", "/static/portals/anime_hero.jpg", "BV15e1BzeEoj"),
            ("去你的岛", "我们总会和好的治愈物语", "9.5", "/static/portals/anime_poster_alt.jpg", "BV1Mr1ezGEva"),
            ("长安三万里", "盛唐诗意画卷与知己豪情", "9.7", "/static/covers/BV12CyUzVEBP.jpg", "BV12CyUzVEBP"),
            ("星际迷航：新纪元", "探索未知星域的史诗航程", "9.4", "/static/covers/BV1Y11kzrEMd.jpg", "BV1Y11kzrEMd"),
            ("记忆碎片", "反转不断的烧脑悬疑经典", "9.3", "/static/covers/BV1xc1CzhE62.jpg", "BV1xc1CzhE62"),
            ("纽约漫游记", "不打卡景点的城市人文实录", "8.9", "/static/covers/BV19g1vzHEMb.jpg", "BV19g1vzHEMb"),
            ("赛博音浪夜", "霓虹都市里的青春乐队传奇", "9.0", "/static/portals/mall_hero.jpg", "BV1zJ1ez4Egt"),
            ("白蛇：浮生", "千年一遇的浪漫东方神话", "9.2", "/static/covers/BV1tBkezYELo.jpg", "BV1tBkezYELo"),
            ("老江湖", "笑泪交织的市井侠义风云", "8.8", "/static/covers/BV1tM1BznECX.jpg", "BV1tM1BznECX"),
            ("追梦少年团", "温暖治愈的成长喜剧物语", "8.7", "/static/covers/BV1XP1kzzE8q.jpg", "BV1XP1kzzE8q"),
        ]
        by_bvid = {v["bvid"]: v for v in vids}
        movies = []
        for idx, (t, sub, sc, cover_url, bvid) in enumerate(movies_meta):
            v = by_bvid.get(bvid, vids[idx % len(vids)])
            movies.append({
                "title": t,
                "subtitle": sub,
                "score": sc,
                "cover": cover_url,
                "bvid": v["bvid"],
                "views": v["views"],
            })
        return render_template(
            "movie_portal.html",
            featured_movies=movies[:6],
            rated_movies=movies[2:10],
            top_movies=movies[:7],
            active_genre=active_genre,
            active_region=active_region,
            query="",
        )
    finally:
        conn.close()


@app.route("/live")
def live_portal():
    active_cat = request.args.get("cat", "全部").strip() or "全部"
    live_categories = ["全部", "娱乐", "虚拟主播", "游戏", "电台", "生活", "知识", "购物", "团播", "聊天室", "赛事", "帮我玩", "互动玩法"]
    conn = get_conn()
    try:
        vids = _portal_videos(conn, 20)
        # Put gaming/ACG/music/tech streams ahead of food videos for authentic Bilibili Live hero
        vids.sort(key=lambda x: (0 if x["channel"] in ("游戏", "动画", "音乐", "科技") else 1, -int(x["views"])))
        area_cycle = ["绝区零", "虚拟主播", "自习室", "手工绘画", "科技直播", "英雄联盟", "电台助眠", "户外生活", "知识科普", "音乐现场"]
        all_rooms = []
        for idx, v in enumerate(vids[:15]):
            area = area_cycle[idx % len(area_cycle)]
            all_rooms.append({
                "title": v["title"],
                "host": v["owner_name"],
                "avatar": v["owner_avatar"],
                "cover": v["cover"],
                "bvid": v["bvid"],
                "area": area,
                "online": fmt_count(max(1200, v["views"] // 8)),
                "cat": live_categories[(idx % (len(live_categories) - 1)) + 1],
            })
        rooms = [r for r in all_rooms if active_cat == "全部" or r["cat"] == active_cat] or all_rooms[:10]
        return render_template(
            "live_portal.html",
            live_categories=live_categories,
            active_cat=active_cat,
            active_room=rooms[0],
            followed_rooms=all_rooms[1:3],
            side_rooms=all_rooms[2:6],
            rooms=rooms[:10],
            query="",
        )
    finally:
        conn.close()


@app.route("/mall")
def mall_portal():
    active_tab = request.args.get("tab", "ticket").strip()
    active_city = request.args.get("city", "全国").strip() or "全国"
    active_kind = request.args.get("kind", "全部").strip() or "全部"
    active_when = request.args.get("when", "全部时间").strip() or "全部时间"
    cities = ["全国", "北京", "上海", "广州", "成都", "杭州", "深圳", "武汉", "重庆", "沈阳"]
    kinds = ["全部", "展览", "演出", "赛事", "本地生活", "only同人展"]
    conn = get_conn()
    try:
        vids = _portal_videos(conn, 12)
        all_events = [
            {"title": "上海 · BilibiliWorld 2026 冬季嘉年华", "city": "上海", "kind": "展览", "date_range": "2026-12-19 - 2026-12-21", "venue": "国家会展中心（上海）", "price": 128, "exclusive": True, "cover": "/static/portals/mall_hero.jpg"},
            {"title": "杭州 · 二次元同人ONLY展 · 空海逢音", "city": "杭州", "kind": "only同人展", "date_range": "2026-12-19", "venue": "杭州国际博览中心 zpark街区", "price": 78, "exclusive": True, "cover": "/static/portals/anime_hero.jpg"},
            {"title": "北京 · 交响动漫视听音乐会 2026巡演", "city": "北京", "kind": "演出", "date_range": "2026-12-20 19:30", "venue": "北京展览馆剧场", "price": 180, "exclusive": True, "cover": "/static/portals/anime_poster_alt.jpg"},
            {"title": "广州 · 萤火虫动漫游戏嘉年华 跨年专场", "city": "广州", "kind": "展览", "date_range": "2026-12-30 - 2027-01-01", "venue": "琶洲保利世贸博览馆", "price": 85, "exclusive": True, "cover": "/static/covers/BV1Y11kzrEMd.jpg"},
            {"title": "成都 · 2026 国际电竞大师邀请赛总决赛", "city": "成都", "kind": "赛事", "date_range": "2026-12-26 - 2026-12-27", "venue": "成都金融城演艺中心", "price": 220, "exclusive": True, "cover": "/static/covers/BV1tBkezYELo.jpg"},
            {"title": "深圳 · 国风主题沉浸艺术展 · 山海万象", "city": "深圳", "kind": "本地生活", "date_range": "2026-12-12 - 2027-02-15", "venue": "海上世界文化艺术中心", "price": 68, "exclusive": False, "cover": "/static/portals/guochuang_hero.jpg"},
            {"title": "武汉 · 光谷ACG冬季动漫盛典", "city": "武汉", "kind": "展览", "date_range": "2026-12-20 - 2026-12-21", "venue": "中国光谷科技会展中心", "price": 65, "exclusive": True, "cover": "/static/covers/BV1MZkvzzESB.jpg"},
            {"title": "上海 · 热门IP限定主题餐厅冬日企划", "city": "上海", "kind": "本地生活", "date_range": "2026-12-01 - 2027-01-20", "venue": "静安大悦城北座", "price": 39, "exclusive": True, "cover": "/static/portals/movie_hero.jpg"},
        ]
        filtered = [
            e for e in all_events
            if (active_city == "全国" or e["city"] == active_city)
            and (active_kind == "全部" or e["kind"] == active_kind)
        ] or all_events
        return render_template(
            "mall_portal.html",
            active_tab=active_tab,
            active_city=active_city,
            active_kind=active_kind,
            active_when=active_when,
            cities=cities,
            kinds=kinds,
            events=filtered,
            query="",
        )
    finally:
        conn.close()


@app.route("/read")
@app.route("/read/home")
def read_portal():
    active_cat = request.args.get("cat", "推荐").strip() or "推荐"
    active_sort = request.args.get("sort", "hot").strip()
    categories = ["推荐", "科技", "游戏", "动画", "知识", "美食", "音乐", "生活"]
    conn = get_conn()
    try:
        vids = _portal_videos(conn, 16)
        articles = []
        for idx, v in enumerate(vids[:12]):
            articles.append({
                "title": f"【深度专栏】{v['title']}",
                "collection": "来自文集" if idx % 3 == 0 else "",
                "excerpt": (v.get("description") or v["title"])[:110],
                "body": f"{v.get('description') or v['title']}\n\n本文整理自 UP 主 {v['owner_name']} 的深度分享与观众高频讨论要点，涵盖背景解析、关键细节拆解与后续延伸参考，欢迎在评论区继续交流。",
                "author": v["owner_name"],
                "avatar": v["owner_avatar"],
                "category": v["channel"],
                "views": max(320, v["views"] // 12),
                "likes": max(24, v["likes"] // 30),
                "comments": max(6, v["danmaku_count"] // 10),
                "cover": v["cover"],
                "bvid": v["bvid"],
            })
        if active_cat != "推荐":
            filtered = [a for a in articles if a["category"] == active_cat] or articles
        else:
            filtered = articles
        if active_sort == "new":
            filtered = list(reversed(filtered))
        return render_template(
            "read_portal.html",
            categories=categories,
            active_cat=active_cat,
            active_sort=active_sort,
            articles=filtered,
            query="",
        )
    finally:
        conn.close()


@app.route("/cheese")
def cheese_portal():
    active_cat = request.args.get("cat", "全部分类").strip() or "全部分类"
    q = request.args.get("q", "").strip()
    categories = ["全部分类", "通识科普", "兴趣生活", "语言学习", "考研", "考试·考证", "影视·创作", "AI·互联网", "职业职场", "个人成长"]
    conn = get_conn()
    try:
        vids = _portal_videos(conn, 16)
        course_specs = [
            ("【上新5折】Python + AI 智能体从零到实战全栈课", "零基础构建多模态应用与自动化工作流", 36, "券后 199 元起", "398 元", "AI·互联网", "/static/portals/cheese_hero.jpg", "BV15c1QzYE3t"),
            ("【限时特惠】氛围感人像与电影级剪辑实战指南", "从构图布光到达芬奇调色一站精通", 22, "券后 99 元起", "198 元", "影视·创作", "/static/portals/movie_hero.jpg", "BV19g1vzHEMb"),
            ("【0元抢学】2027 考研英语与理工科实验方法论", "真题逻辑拆解与科研效率提升精讲", 128, "免费", "99 元", "考研", "/static/covers/BV1es1RzCEHr.jpg", "BV1es1RzCEHr"),
            ("【名师通识】中国诗词文化与历史思想十讲", "用现代视角重新理解李白与经典人生选择", 24, "券后 90 元起", "180 元", "通识科普", "/static/covers/BV12CyUzVEBP.jpg", "BV12CyUzVEBP"),
            ("【高效提升】硬核计算机底层与硬件架构实战课", "操作系统、显存调度与高性能优化精讲", 44, "券后 232 元起", "388 元", "职业职场", "/static/covers/BV15c1QzYE3t.jpg", "BV15c1QzYE3t"),
            ("【零基础直达】日语 N5-N2 动漫沉浸式全程班", "高频日常表达与听力精练配套题库", 88, "券后 499 元起", "999 元", "语言学习", "/static/portals/anime_poster_alt.jpg", "BV15e1BzeEoj"),
            ("【进阶实战】深度学习与大模型微调工程课", "PyTorch 源码级实践与推理加速", 40, "券后 269 元起", "499 元", "AI·互联网", "/static/portals/cheese_hero.jpg", "BV1771CzSEso"),
            ("【生活美学】家庭料理与创意炒饭入门课", "20道零失败家常硬菜与摆盘美学", 18, "券后 69 元起", "129 元", "兴趣生活", "/static/covers/BV1ZZ1azQEkJ.jpg", "BV1ZZ1azQEkJ"),
            ("【个人成长】宏观经济与社会观察分析方法", "构建独立思考框架与高质量表达能力", 16, "券后 59 元起", "118 元", "个人成长", "/static/covers/BV1KF1CzwE1x.jpg", "BV1KF1CzwE1x"),
            ("【设计实战】二次元原画构图与光影氛围系统课", "从线条透视到商业级插画落地全流程", 30, "券后 149 元起", "298 元", "影视·创作", "/static/portals/anime_hero.jpg", "BV1Y11kzrEMd"),
        ]
        by_bvid = {v["bvid"]: v for v in vids}
        all_courses = []
        for idx, (t, sub, lessons, p, orig, cat, cover_url, bvid) in enumerate(course_specs):
            v = by_bvid.get(bvid, vids[idx % len(vids)])
            all_courses.append({
                "title": t,
                "subtitle": sub,
                "lessons": lessons,
                "price_label": p,
                "orig_price": orig,
                "category": cat,
                "views": v["views"],
                "cover": cover_url,
                "bvid": v["bvid"],
            })
        filtered = [
            c for c in all_courses
            if (active_cat == "全部分类" or c["category"] == active_cat)
            and (not q or q.lower() in c["title"].lower() or q.lower() in c["subtitle"].lower())
        ] or all_courses
        return render_template(
            "cheese_portal.html",
            categories=categories,
            active_cat=active_cat,
            q=q,
            hero_courses=all_courses[:6],
            courses=filtered[:6],
            new_courses=all_courses[4:8],
            rank_courses=all_courses[:5],
            query="",
        )
    finally:
        conn.close()


@app.route("/vip")
@app.route("/big")
def vip_page():
    conn = get_conn()
    try:
        vids = _portal_videos(conn, 16)
        vip_meta = [
            ("欢迎来龙餐馆", "院线独播 · 4K臻彩视听", "全片 118分钟", "9.2", "/static/portals/movie_hero.jpg", "BV1Mr1ezGEva"),
            ("凡人修仙传：星海飞驰", "大会员抢先看1集", "更新至132话", "9.7", "/static/portals/guochuang_hero.jpg", "BV1Y11kzrEMd"),
            ("葬送的芙莉莲", "高分殿堂级奇幻番剧", "全28话", "9.9", "/static/portals/anime_hero.jpg", "BV15e1BzeEoj"),
            ("孤独摇滚！", "4K超清杜比音质专享", "全12话", "9.9", "/static/portals/anime_poster_alt.jpg", "BV1zJ1ez4Egt"),
            ("牧神记", "每周日11:00抢先更新", "更新至18话", "9.8", "/static/covers/BV1Y11kzrEMd.jpg", "BV1Y11kzrEMd"),
            ("中国奇谭", "B站出品国风动画精选", "全8话", "9.8", "/static/covers/BV1tBkezYELo.jpg", "BV1tBkezYELo"),
            ("长安三万里", "院线高分国漫免费看", "全片 168分钟", "9.7", "/static/covers/BV12CyUzVEBP.jpg", "BV12CyUzVEBP"),
            ("迷宫饭", "全集畅看 · 会员专享", "全24话", "9.8", "/static/covers/BV1KB1rztE4P.jpg", "BV1KB1rztE4P"),
            ("时光代理人", "悬疑治愈口碑佳作", "全24话", "9.8", "/static/covers/BV1u91kzKEBj.jpg", "BV1u91kzKEBj"),
            ("罗小黑战记", "4K修复版独家放送", "全40话", "9.9", "/static/covers/BV15e1BzeEoj.jpg", "BV15e1BzeEoj"),
            ("赛博音浪嘉年华", "Live现场4K杜比全景声", "全片 96分钟", "9.6", "/static/portals/mall_hero.jpg", "BV1zJ1ez4Egt"),
            ("人生一串 第4季", "B站出品深夜美食纪录片", "全6集", "9.6", "/static/covers/BV1ZZ1azQEkJ.jpg", "BV1ZZ1azQEkJ"),
        ]
        by_bvid = {v["bvid"]: v for v in vids}
        vip_shows = []
        for idx, (t, sub, ep, sc, cover_url, bvid) in enumerate(vip_meta):
            v = by_bvid.get(bvid, vids[idx % len(vids)])
            vip_shows.append({
                "title": t,
                "subtitle": sub,
                "ep_label": ep,
                "score": sc,
                "cover": cover_url,
                "bvid": v["bvid"],
            })
        return render_template("vip.html", vip_shows=vip_shows, query="")
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Stateful Account-Scoped Write APIs (All require signed-in session!)
# ---------------------------------------------------------------------------

@app.route("/api/video/<bvid>/action", methods=["POST"])
def api_video_action(bvid: str):
    data = request.get_json(silent=True) or {}
    action = str(data.get("action") or "").strip()
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return jsonify({"ok": False, "auth_required": True, "error": "请先登录"}), 401
        uid = user["uid"]
        v_row = conn.execute("SELECT * FROM videos WHERE bvid = ?", (bvid,)).fetchone()
        if not v_row:
            return jsonify({"ok": False, "error": "视频不存在"}), 404
        v = dict(v_row)
        now = int(time.time())

        act_row = conn.execute(
            "SELECT * FROM user_video_actions WHERE uid = ? AND bvid = ?", (uid, bvid)
        ).fetchone()
        if not act_row:
            conn.execute(
                "INSERT INTO user_video_actions(uid, bvid, updated_at) VALUES (?, ?, ?)", (uid, bvid, now)
            )
            act = {"is_liked": 0, "coin_count": 0, "is_favorited": 0, "is_watch_later": 0}
        else:
            act = dict(act_row)

        already_coined = False
        if action == "like":
            new_val = 0 if act["is_liked"] else 1
            delta = 1 if new_val else -1
            conn.execute("UPDATE user_video_actions SET is_liked = ?, updated_at = ? WHERE uid = ? AND bvid = ?", (new_val, now, uid, bvid))
            conn.execute("UPDATE videos SET likes = MAX(0, likes + ?) WHERE bvid = ?", (delta, bvid))
        elif action == "coin":
            amount = max(1, min(2, int(data.get("amount") or 1)))
            if act["coin_count"] >= 2:
                already_coined = True
            else:
                add_amt = min(amount, 2 - act["coin_count"])
                if user["coins"] < add_amt:
                    return jsonify({"ok": False, "error": "硬币余额不足"}), 400
                conn.execute("UPDATE users SET coins = coins - ? WHERE uid = ?", (add_amt, uid))
                conn.execute(
                    "UPDATE user_video_actions SET coin_count = coin_count + ?, is_liked = 1, updated_at = ? WHERE uid = ? AND bvid = ?",
                    (add_amt, now, uid, bvid),
                )
                like_delta = 0 if act["is_liked"] else 1
                conn.execute(
                    "UPDATE videos SET coins = coins + ?, likes = likes + ? WHERE bvid = ?",
                    (add_amt, like_delta, bvid),
                )
        elif action == "favorite":
            folder_id = data.get("folder_id")
            if folder_id is not None and str(folder_id).isdigit():
                fid = int(folder_id)
                exists = conn.execute(
                    "SELECT 1 FROM favorite_items WHERE folder_id = ? AND bvid = ?", (fid, bvid)
                ).fetchone()
                if exists:
                    conn.execute("DELETE FROM favorite_items WHERE folder_id = ? AND bvid = ?", (fid, bvid))
                else:
                    conn.execute(
                        "INSERT OR IGNORE INTO favorite_items(folder_id, uid, bvid, added_at) VALUES (?, ?, ?, ?)",
                        (fid, uid, bvid, now),
                    )
            else:
                def_f = conn.execute(
                    "SELECT id FROM favorite_folders WHERE uid = ? ORDER BY is_default DESC, id ASC LIMIT 1", (uid,)
                ).fetchone()
                if def_f:
                    fid = int(def_f["id"])
                    if act["is_favorited"]:
                        conn.execute("DELETE FROM favorite_items WHERE uid = ? AND bvid = ?", (uid, bvid))
                    else:
                        conn.execute(
                            "INSERT OR IGNORE INTO favorite_items(folder_id, uid, bvid, added_at) VALUES (?, ?, ?, ?)",
                            (fid, uid, bvid, now),
                        )
            still_fav = 1 if conn.execute("SELECT 1 FROM favorite_items WHERE uid = ? AND bvid = ?", (uid, bvid)).fetchone() else 0
            delta = still_fav - int(act["is_favorited"])
            conn.execute("UPDATE user_video_actions SET is_favorited = ?, updated_at = ? WHERE uid = ? AND bvid = ?", (still_fav, now, uid, bvid))
            if delta:
                conn.execute("UPDATE videos SET favorites = MAX(0, favorites + ?) WHERE bvid = ?", (delta, bvid))
        elif action == "watch_later":
            new_val = 0 if act["is_watch_later"] else 1
            conn.execute("UPDATE user_video_actions SET is_watch_later = ?, updated_at = ? WHERE uid = ? AND bvid = ?", (new_val, now, uid, bvid))
        elif action == "share":
            conn.execute("UPDATE videos SET shares = shares + 1 WHERE bvid = ?", (bvid,))
        elif action == "follow":
            target_uid = int(v["owner_mid"])
            exists = conn.execute(
                "SELECT 1 FROM follows WHERE follower_uid = ? AND target_uid = ?", (uid, target_uid)
            ).fetchone()
            if exists:
                conn.execute("DELETE FROM follows WHERE follower_uid = ? AND target_uid = ?", (uid, target_uid))
                conn.execute("UPDATE users SET follower_count = MAX(0, follower_count - 1) WHERE uid = ?", (target_uid,))
            else:
                conn.execute(
                    "INSERT INTO follows(follower_uid, target_uid, created_at) VALUES (?, ?, ?)", (uid, target_uid, now)
                )
                conn.execute("UPDATE users SET follower_count = follower_count + 1 WHERE uid = ?", (target_uid,))
        elif action == "triple":
            # Atomic 一键三连 (Like + Coin + Favorite) synced across Web / Desktop / Mobile
            like_delta = 0 if act["is_liked"] else 1
            coin_add = 1 if (act["coin_count"] < 2 and user["coins"] >= 1) else 0
            if coin_add:
                conn.execute("UPDATE users SET coins = coins - ? WHERE uid = ?", (coin_add, uid))
            def_f = conn.execute(
                "SELECT id FROM favorite_folders WHERE uid = ? ORDER BY is_default DESC, id ASC LIMIT 1", (uid,)
            ).fetchone()
            fav_delta = 0
            if def_f and not act["is_favorited"]:
                conn.execute(
                    "INSERT OR IGNORE INTO favorite_items(folder_id, uid, bvid, added_at) VALUES (?, ?, ?, ?)",
                    (int(def_f["id"]), uid, bvid, now),
                )
                fav_delta = 1
            conn.execute(
                """UPDATE user_video_actions
                   SET is_liked = 1, coin_count = coin_count + ?, is_favorited = 1, updated_at = ?
                   WHERE uid = ? AND bvid = ?""",
                (coin_add, now, uid, bvid),
            )
            conn.execute(
                "UPDATE videos SET likes = likes + ?, coins = coins + ?, favorites = favorites + ? WHERE bvid = ?",
                (like_delta, coin_add, fav_delta, bvid),
            )
        else:
            return jsonify({"ok": False, "error": "未知操作"}), 400

        surface = str(data.get("surface") or request.headers.get("X-Bili-Surface") or "web")
        act_cn = {"like": "点赞", "coin": "投币", "favorite": "收藏", "watch_later": "稍后再看", "share": "分享", "follow": "关注", "triple": "一键三连"}.get(action, action)
        record_sync_event(conn, surface, action, f"{act_cn}《{v['title'][:14]}》", bvid=bvid, uid=uid)
        conn.commit()
        updated_v = dict(conn.execute("SELECT * FROM videos WHERE bvid = ?", (bvid,)).fetchone())
        updated_act = dict(conn.execute("SELECT * FROM user_video_actions WHERE uid = ? AND bvid = ?", (uid, bvid)).fetchone())
        is_followed = bool(
            conn.execute("SELECT 1 FROM follows WHERE follower_uid = ? AND target_uid = ?", (uid, v["owner_mid"])).fetchone()
        )
        coins_left = int(conn.execute("SELECT coins FROM users WHERE uid = ?", (uid,)).fetchone()[0])
        return jsonify(
            {
                "ok": True,
                "already_coined": already_coined,
                "coins_left": coins_left,
                "is_followed": is_followed,
                "video": {**updated_v, **updated_act},
            }
        )
    finally:
        conn.close()


@app.route("/api/users/<int:target_uid>/follow", methods=["POST"])
def api_follow_user(target_uid: int):
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return jsonify({"ok": False, "auth_required": True, "error": "请先登录"}), 401
        uid = user["uid"]
        if uid == target_uid:
            return jsonify({"ok": False, "error": "不能关注自己"}), 400
        exists = conn.execute(
            "SELECT 1 FROM follows WHERE follower_uid = ? AND target_uid = ?", (uid, target_uid)
        ).fetchone()
        if exists:
            conn.execute("DELETE FROM follows WHERE follower_uid = ? AND target_uid = ?", (uid, target_uid))
            conn.execute("UPDATE users SET follower_count = MAX(0, follower_count - 1) WHERE uid = ?", (target_uid,))
            followed = False
        else:
            conn.execute(
                "INSERT INTO follows(follower_uid, target_uid, created_at) VALUES (?, ?, ?)",
                (uid, target_uid, int(time.time())),
            )
            conn.execute("UPDATE users SET follower_count = follower_count + 1 WHERE uid = ?", (target_uid,))
            followed = True
        conn.commit()
        fc = int(conn.execute("SELECT follower_count FROM users WHERE uid = ?", (target_uid,)).fetchone()[0])
        return jsonify({"ok": True, "is_followed": followed, "follower_count": fc})
    finally:
        conn.close()


@app.route("/api/video/<bvid>/danmaku", methods=["POST"])
def api_send_danmaku(bvid: str):
    data = request.get_json(silent=True) or {}
    text = str(data.get("text") or "").strip()[:60]
    color = str(data.get("color") or "#ffffff").strip()
    time_sec = max(0, int(data.get("time_sec") or 0))
    if not text:
        return jsonify({"ok": False, "error": "弹幕内容不能为空"}), 400
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return jsonify({"ok": False, "auth_required": True, "error": "请先登录后发送弹幕"}), 401
        if not conn.execute("SELECT 1 FROM videos WHERE bvid = ?", (bvid,)).fetchone():
            return jsonify({"ok": False, "error": "视频不存在"}), 404
        now = int(time.time())
        cur = conn.execute(
            """INSERT INTO danmaku(bvid, time_sec, text, color, mode, author_uid, author, created_at)
               VALUES (?, ?, ?, ?, 'scroll', ?, ?, ?)""",
            (bvid, time_sec, text, color, user["uid"], user["uname"], now),
        )
        conn.execute("UPDATE videos SET danmaku_count = danmaku_count + 1 WHERE bvid = ?", (bvid,))
        surface = str(data.get("surface") or request.headers.get("X-Bili-Surface") or "web")
        record_sync_event(conn, surface, "danmaku", f"发送弹幕「{text[:14]}」", bvid=bvid, uid=user["uid"])
        conn.commit()
        dm_count = int(conn.execute("SELECT danmaku_count FROM videos WHERE bvid = ?", (bvid,)).fetchone()[0])
        return jsonify(
            {
                "ok": True,
                "danmaku_count": dm_count,
                "danmaku": {
                    "id": cur.lastrowid,
                    "time_sec": time_sec,
                    "text": text,
                    "color": color,
                    "author": user["uname"],
                },
            }
        )
    finally:
        conn.close()


@app.route("/api/video/<bvid>/comments", methods=["POST"])
def api_post_comment(bvid: str):
    data = request.get_json(silent=True) or {}
    content = str(data.get("content") or "").strip()[:500]
    parent_id = data.get("parent_id")
    if parent_id is not None and str(parent_id).isdigit():
        parent_id = int(parent_id)
    else:
        parent_id = None
    if not content:
        return jsonify({"ok": False, "error": "评论内容不能为空"}), 400
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return jsonify({"ok": False, "auth_required": True, "error": "请先登录后发表评论"}), 401
        if not conn.execute("SELECT 1 FROM videos WHERE bvid = ?", (bvid,)).fetchone():
            return jsonify({"ok": False, "error": "视频不存在"}), 404
        now = int(time.time())
        cur = conn.execute(
            """INSERT INTO comments(bvid, parent_id, author_uid, author, author_avatar, content, likes, created_at)
               VALUES (?, ?, ?, ?, ?, ?, 0, ?)""",
            (bvid, parent_id, user["uid"], user["uname"], user["avatar"], content, now),
        )
        surface = str(data.get("surface") or request.headers.get("X-Bili-Surface") or "web")
        record_sync_event(conn, surface, "comment", f"发表评论「{content[:14]}」", bvid=bvid, uid=user["uid"])
        conn.commit()
        return jsonify(
            {
                "ok": True,
                "comment": {
                    "id": cur.lastrowid,
                    "parent_id": parent_id,
                    "author_uid": user["uid"],
                    "author": user["uname"],
                    "author_avatar": user["avatar"],
                    "content": content,
                    "likes": 0,
                    "created_str": fmt_datetime(now),
                },
            }
        )
    finally:
        conn.close()


@app.route("/api/comments/<int:comment_id>/like", methods=["POST"])
def api_like_comment(comment_id: int):
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return jsonify({"ok": False, "auth_required": True, "error": "请先登录"}), 401
        uid = user["uid"]
        row = conn.execute("SELECT * FROM comments WHERE id = ?", (comment_id,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "评论不存在"}), 404
        exists = conn.execute(
            "SELECT 1 FROM comment_likes WHERE uid = ? AND comment_id = ?", (uid, comment_id)
        ).fetchone()
        if exists:
            conn.execute("DELETE FROM comment_likes WHERE uid = ? AND comment_id = ?", (uid, comment_id))
            conn.execute("UPDATE comments SET likes = MAX(0, likes - 1) WHERE id = ?", (comment_id,))
            liked = False
        else:
            conn.execute("INSERT INTO comment_likes(uid, comment_id) VALUES (?, ?)", (uid, comment_id))
            conn.execute("UPDATE comments SET likes = likes + 1 WHERE id = ?", (comment_id,))
            liked = True
        conn.commit()
        likes = int(conn.execute("SELECT likes FROM comments WHERE id = ?", (comment_id,)).fetchone()[0])
        return jsonify({"ok": True, "comment": {"id": comment_id, "likes": likes, "is_liked": liked}})
    finally:
        conn.close()


@app.route("/api/comments/<int:comment_id>/delete", methods=["POST"])
def api_delete_comment(comment_id: int):
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return jsonify({"ok": False, "auth_required": True, "error": "请先登录"}), 401
        row = conn.execute("SELECT author_uid FROM comments WHERE id = ?", (comment_id,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "评论不存在"}), 404
        if int(row["author_uid"]) != user["uid"]:
            return jsonify({"ok": False, "error": "只能删除自己的评论"}), 403
        conn.execute("DELETE FROM comments WHERE id = ? OR parent_id = ?", (comment_id, comment_id))
        conn.commit()
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.route("/api/video/<bvid>/progress", methods=["POST"])
def api_save_progress(bvid: str):
    data = request.get_json(silent=True) or {}
    sec = max(0, int(data.get("time_sec") or 0))
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return jsonify({"ok": True, "persisted": False})
        now = int(time.time())
        conn.execute(
            """INSERT INTO watch_history(uid, bvid, last_sec, watched_at) VALUES (?, ?, ?, ?)
               ON CONFLICT(uid, bvid) DO UPDATE SET last_sec = excluded.last_sec, watched_at = excluded.watched_at""",
            (user["uid"], bvid, sec, now),
        )
        conn.commit()
        return jsonify({"ok": True, "persisted": True, "time_sec": sec})
    finally:
        conn.close()


@app.route("/api/favorites/folders", methods=["POST"])
def api_create_folder():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name") or "").strip()[:24]
    if not name:
        return jsonify({"ok": False, "error": "收藏夹名称不能为空"}), 400
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return jsonify({"ok": False, "auth_required": True, "error": "请先登录"}), 401
        cur = conn.execute(
            "INSERT INTO favorite_folders(uid, name, is_default, created_at) VALUES (?, ?, 0, ?)",
            (user["uid"], name, int(time.time())),
        )
        conn.commit()
        return jsonify({"ok": True, "folder": {"id": cur.lastrowid, "name": name}})
    finally:
        conn.close()


@app.route("/api/history/clear", methods=["POST"])
def api_clear_history():
    data = request.get_json(silent=True) or {}
    bvid = str(data.get("bvid") or "").strip()
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return jsonify({"ok": False, "auth_required": True, "error": "请先登录"}), 401
        if bvid:
            conn.execute("DELETE FROM watch_history WHERE uid = ? AND bvid = ?", (user["uid"], bvid))
        else:
            conn.execute("DELETE FROM watch_history WHERE uid = ?", (user["uid"],))
        conn.commit()
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.route("/api/dynamics", methods=["POST"])
def api_post_dynamic():
    data = request.get_json(silent=True) or {}
    content = str(data.get("content") or "").strip()[:400]
    if not content:
        return jsonify({"ok": False, "error": "动态内容不能为空"}), 400
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return jsonify({"ok": False, "auth_required": True, "error": "请先登录后发布动态"}), 401
        now = int(time.time())
        cur = conn.execute(
            "INSERT INTO dynamics(uid, content, bvid, likes, created_at) VALUES (?, ?, NULL, 0, ?)",
            (user["uid"], content, now),
        )
        surface = str(data.get("surface") or request.headers.get("X-Bili-Surface") or "web")
        record_sync_event(conn, surface, "dynamic", f"发布动态「{content[:14]}」", uid=user["uid"])
        conn.commit()
        return jsonify(
            {
                "ok": True,
                "dynamic": {
                    "id": cur.lastrowid,
                    "uid": user["uid"],
                    "uname": user["uname"],
                    "avatar": user["avatar"],
                    "content": content,
                    "likes": 0,
                    "created_str": fmt_datetime(now),
                },
            }
        )
    finally:
        conn.close()


@app.route("/api/dynamics/<int:dyn_id>/like", methods=["POST"])
def api_like_dynamic(dyn_id: int):
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return jsonify({"ok": False, "auth_required": True, "error": "请先登录"}), 401
        uid = user["uid"]
        exists = conn.execute("SELECT 1 FROM dynamic_likes WHERE uid = ? AND dynamic_id = ?", (uid, dyn_id)).fetchone()
        if exists:
            conn.execute("DELETE FROM dynamic_likes WHERE uid = ? AND dynamic_id = ?", (uid, dyn_id))
            conn.execute("UPDATE dynamics SET likes = MAX(0, likes - 1) WHERE id = ?", (dyn_id,))
            liked = False
        else:
            conn.execute("INSERT INTO dynamic_likes(uid, dynamic_id) VALUES (?, ?)", (uid, dyn_id))
            conn.execute("UPDATE dynamics SET likes = likes + 1 WHERE id = ?", (dyn_id,))
            liked = True
        conn.commit()
        likes = int(conn.execute("SELECT likes FROM dynamics WHERE id = ?", (dyn_id,)).fetchone()[0])
        return jsonify({"ok": True, "likes": likes, "is_liked": liked})
    finally:
        conn.close()


@app.route("/api/messages/send", methods=["POST"])
def api_send_message():
    data = request.get_json(silent=True) or {}
    to_uid = int(data.get("to_uid") or 0)
    content = str(data.get("content") or "").strip()[:400]
    if not to_uid or not content:
        return jsonify({"ok": False, "error": "请选择收件人并输入消息内容"}), 400
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return jsonify({"ok": False, "auth_required": True, "error": "请先登录"}), 401
        target = conn.execute("SELECT uid, uname, avatar FROM users WHERE uid = ?", (to_uid,)).fetchone()
        if not target:
            return jsonify({"ok": False, "error": "目标用户不存在"}), 404
        now = int(time.time())
        cur = conn.execute(
            """INSERT INTO messages(sender_uid, receiver_uid, category, content, related_bvid, is_read, created_at)
               VALUES (?, ?, 'chat', ?, NULL, 0, ?)""",
            (user["uid"], to_uid, content, now),
        )
        conn.commit()
        return jsonify(
            {
                "ok": True,
                "message": {
                    "id": cur.lastrowid,
                    "sender_name": user["uname"],
                    "sender_avatar": user["avatar"],
                    "receiver_name": target["uname"],
                    "content": content,
                    "created_str": fmt_datetime(now),
                },
            }
        )
    finally:
        conn.close()


@app.route("/api/creator/publish", methods=["POST"])
def api_creator_publish():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title") or "").strip()[:80]
    channel = str(data.get("channel") or "生活").strip()
    desc = str(data.get("description") or "").strip()[:400]
    cover = str(data.get("cover") or "").strip()
    if not title:
        return jsonify({"ok": False, "error": "请填写稿件标题"}), 400
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not user:
            return jsonify({"ok": False, "auth_required": True, "error": "请先登录后投稿"}), 401
        if not cover.startswith("/static/"):
            row = conn.execute("SELECT cover FROM videos ORDER BY pubdate DESC LIMIT 1").fetchone()
            cover = row["cover"] if row else "/static/banners/header_banner.jpg"
        now = int(time.time())
        bvid = f"BV1u{secrets.token_hex(4).upper()}"
        conn.execute(
            """INSERT INTO videos(
                bvid, aid, cid, title, description, channel, tname, duration, pubdate,
                cover, owner_mid, owner_name, owner_avatar, views, danmaku_count,
                likes, coins, favorites, shares
            ) VALUES (?, 0, 0, ?, ?, ?, ?, 180, ?, ?, ?, ?, ?, 1, 0, 0, 0, 0, 0)""",
            (bvid, title, desc, channel, channel, now, cover, user["uid"], user["uname"], user["avatar"]),
        )
        conn.execute("INSERT INTO video_frames(bvid, seq, time_sec, src) VALUES (?, 0, 0, ?)", (bvid, cover))
        conn.execute(
            "INSERT INTO dynamics(uid, content, bvid, likes, created_at) VALUES (?, ?, ?, 0, ?)",
            (user["uid"], f"发布了新投稿《{title}》，欢迎三连支持！", bvid, now),
        )
        surface = str(data.get("surface") or request.headers.get("X-Bili-Surface") or "web")
        record_sync_event(conn, surface, "publish", f"新投稿《{title[:14]}》", bvid=bvid, uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "bvid": bvid, "url": f"/video/{bvid}"})
    finally:
        conn.close()


@app.route("/_reset", methods=["POST", "GET"])
@app.route("/api/reset", methods=["POST", "GET"])
def reset_site():
    digest = reset_runtime_db()
    resp = make_response(jsonify({"ok": True, "site_id": SITE_ID, "runtime_sha256": digest}))
    resp.delete_cookie("bili_session", path="/")
    resp.delete_cookie("bili_logged_out", path="/")
    return resp


@app.route("/_health")
def health():
    ensure_runtime_db()
    conn = get_conn()
    try:
        v_count = conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
        f_count = conn.execute("SELECT COUNT(*) FROM video_frames").fetchone()[0]
        u_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        return jsonify({"ok": True, "site_id": SITE_ID, "videos": v_count, "keyframes": f_count, "users": u_count})
    finally:
        conn.close()


@app.route("/favicon.ico")
def favicon():
    return ("", 204)


ensure_runtime_db()

app.register_blueprint(desktop_bp)
app.register_blueprint(mobile_bp)
app.register_blueprint(triple_bp)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5188")), debug=False)
