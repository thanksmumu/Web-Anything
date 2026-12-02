"""Bilibili Web Pilot — Source-grounded local Flask + SQLite reconstruction with 5-10s keyframe playback."""

from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import time
from typing import Any

from flask import Flask, abort, jsonify, render_template, request

from db import ensure_runtime_db, get_conn, reset_runtime_db


ROOT = Path(__file__).resolve().parent
SITE_ID = "bilibili-pilot"
CHANNELS = ["全部", "游戏", "动画", "科技数码", "知识", "生活"]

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
        return "2026-12-01"
    return datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%d %H:%M")


app.jinja_env.filters["fmt_count"] = fmt_count
app.jinja_env.filters["fmt_duration"] = fmt_duration
app.jinja_env.filters["fmt_date"] = fmt_date


def _attach_preview_frames(conn: Any, videos: list[dict[str, Any]]) -> list[dict[str, Any]]:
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
    for v in videos:
        v["preview_frames"] = by_bvid.get(v["bvid"], [v["cover"]])[:6]
    return videos


@app.context_processor
def inject_globals() -> dict[str, Any]:
    conn = get_conn()
    try:
        user = dict(conn.execute("SELECT * FROM user_profile WHERE id=1").fetchone())
        fav_count = conn.execute("SELECT COUNT(*) FROM videos WHERE is_favorited=1").fetchone()[0]
        wl_count = conn.execute("SELECT COUNT(*) FROM videos WHERE is_watch_later=1").fetchone()[0]
        hist_count = conn.execute("SELECT COUNT(*) FROM watch_history").fetchone()[0]
        return {
            "site_id": SITE_ID,
            "channels": CHANNELS,
            "user_profile": user,
            "nav_counts": {"fav": fav_count, "watch_later": wl_count, "history": hist_count},
        }
    finally:
        conn.close()


@app.route("/")
@app.route("/channel/<channel_name>")
def home(channel_name: str = "全部"):
    active_channel = channel_name if channel_name in CHANNELS else "全部"
    offset = max(0, int(request.args.get("offset", "0") or 0))
    conn = get_conn()
    try:
        if active_channel == "全部":
            all_rows = [dict(r) for r in conn.execute("SELECT * FROM videos ORDER BY pubdate DESC").fetchall()]
        else:
            all_rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM videos WHERE channel=? ORDER BY pubdate DESC", (active_channel,)
                ).fetchall()
            ]
        _attach_preview_frames(conn, all_rows)
        # Rotate grid items when user clicks "换一换"
        rotated = all_rows[offset % len(all_rows):] + all_rows[: offset % len(all_rows)] if all_rows else []
        carousel_items = all_rows[:4]
        hero_grid = rotated[:6]
        feed_videos = rotated
        return render_template(
            "home.html",
            active_channel=active_channel,
            carousel_items=carousel_items,
            hero_grid=hero_grid,
            feed_videos=feed_videos,
            next_offset=(offset + 3) % max(1, len(all_rows)),
            query="",
        )
    finally:
        conn.close()


@app.route("/popular")
def popular():
    conn = get_conn()
    try:
        videos = [dict(r) for r in conn.execute("SELECT * FROM videos ORDER BY views DESC").fetchall()]
        _attach_preview_frames(conn, videos)
        return render_template("collection.html", page_title="综合热门", page_sub="按站内真实播放量排序", videos=videos, mode="popular", query="")
    finally:
        conn.close()


@app.route("/favorites")
def favorites():
    tab = request.args.get("tab", "fav")
    conn = get_conn()
    try:
        if tab == "watch_later":
            videos = [dict(r) for r in conn.execute("SELECT * FROM videos WHERE is_watch_later=1 ORDER BY pubdate DESC").fetchall()]
            title = "稍后再看"
        else:
            videos = [dict(r) for r in conn.execute("SELECT * FROM videos WHERE is_favorited=1 ORDER BY pubdate DESC").fetchall()]
            title = "我的收藏夹"
        _attach_preview_frames(conn, videos)
        return render_template("collection.html", page_title=title, page_sub="数据实时持久化在本地 SQLite", videos=videos, mode=tab, query="")
    finally:
        conn.close()


@app.route("/history")
def history():
    conn = get_conn()
    try:
        rows = conn.execute(
            """SELECT v.*, h.last_sec, h.watched_at
               FROM watch_history h JOIN videos v ON v.bvid = h.bvid
               ORDER BY h.watched_at DESC"""
        ).fetchall()
        videos = [dict(r) for r in rows]
        _attach_preview_frames(conn, videos)
        return render_template("collection.html", page_title="观看历史", page_sub="自动记录每个视频观看到的秒数", videos=videos, mode="history", query="")
    finally:
        conn.close()


@app.route("/search")
def search():
    q = request.args.get("q", "").strip()
    channel = request.args.get("channel", "全部").strip()
    order = request.args.get("order", "default").strip()
    order_sql = {
        "views": "views DESC",
        "pubdate": "pubdate DESC",
        "danmaku": "danmaku_count DESC",
    }.get(order, "likes DESC, views DESC")

    conn = get_conn()
    try:
        sql = "SELECT * FROM videos WHERE 1=1"
        params: list[Any] = []
        if q:
            like = f"%{q}%"
            sql += " AND (title LIKE ? OR description LIKE ? OR owner_name LIKE ? OR channel LIKE ? OR bvid LIKE ?)"
            params.extend([like, like, like, like, like])
        if channel and channel != "全部":
            sql += " AND channel = ?"
            params.append(channel)
        sql += f" ORDER BY {order_sql}"
        videos = [dict(r) for r in conn.execute(sql, params).fetchall()]
        _attach_preview_frames(conn, videos)
        return render_template(
            "search.html",
            query=q,
            active_channel=channel,
            active_order=order,
            videos=videos,
        )
    finally:
        conn.close()


@app.route("/video/<bvid>")
def video_detail(bvid: str):
    comment_sort = request.args.get("sort", "hot")
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM videos WHERE bvid=?", (bvid,)).fetchone()
        if not row:
            abort(404)
        video = dict(row)
        # Increment local view count & upsert watch_history
        now = int(time.time())
        conn.execute(
            """INSERT INTO watch_history(bvid, last_sec, watched_at) VALUES (?, 0, ?)
               ON CONFLICT(bvid) DO UPDATE SET watched_at=excluded.watched_at""",
            (bvid, now),
        )
        conn.commit()
        hist_row = conn.execute("SELECT last_sec FROM watch_history WHERE bvid=?", (bvid,)).fetchone()
        resume_sec = int(hist_row["last_sec"]) if hist_row else 0

        frames = [
            dict(r)
            for r in conn.execute(
                "SELECT seq, time_sec, src FROM video_frames WHERE bvid=? ORDER BY seq", (bvid,)
            ).fetchall()
        ]
        danmaku_list = [
            dict(r)
            for r in conn.execute(
                "SELECT id, time_sec, text, color, author, created_at FROM danmaku WHERE bvid=? ORDER BY time_sec, id",
                (bvid,),
            ).fetchall()
        ]
        order_clause = "created_at DESC, id DESC" if comment_sort == "new" else "likes DESC, id DESC"
        comments = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM comments WHERE bvid=? ORDER BY {order_clause}", (bvid,)
            ).fetchall()
        ]
        related = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM videos WHERE bvid != ? ORDER BY (channel = ?) DESC, views DESC LIMIT 8",
                (bvid, video["channel"]),
            ).fetchall()
        ]
        return render_template(
            "video.html",
            video=video,
            frames=frames,
            danmaku_list=danmaku_list,
            comments=comments,
            comment_sort=comment_sort,
            related=related,
            resume_sec=resume_sec,
            query="",
        )
    finally:
        conn.close()


@app.post("/api/video/<bvid>/action")
def video_action(bvid: str):
    payload = request.get_json(silent=True) or {}
    action = str(payload.get("action") or "").strip()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM videos WHERE bvid=?", (bvid,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "video not found"}), 404
        v = dict(row)
        user = dict(conn.execute("SELECT * FROM user_profile WHERE id=1").fetchone())

        if action == "like":
            new_state = 0 if v["is_liked"] else 1
            delta = 1 if new_state else -1
            conn.execute("UPDATE videos SET is_liked=?, likes=MAX(0, likes+?) WHERE bvid=?", (new_state, delta, bvid))
        elif action == "coin":
            if v["is_coined"]:
                return jsonify({"ok": True, "already_coined": True, "coins_left": user["coins"], "video": v})
            if user["coins"] < 1:
                return jsonify({"ok": False, "error": "硬币不足"}), 400
            conn.execute("UPDATE videos SET is_coined=1, coins=coins+1 WHERE bvid=?", (bvid,))
            conn.execute("UPDATE user_profile SET coins=coins-1 WHERE id=1")
        elif action == "favorite":
            new_state = 0 if v["is_favorited"] else 1
            delta = 1 if new_state else -1
            conn.execute("UPDATE videos SET is_favorited=?, favorites=MAX(0, favorites+?) WHERE bvid=?", (new_state, delta, bvid))
        elif action == "watch_later":
            new_state = 0 if v["is_watch_later"] else 1
            conn.execute("UPDATE videos SET is_watch_later=? WHERE bvid=?", (new_state, bvid))
        elif action == "share":
            conn.execute("UPDATE videos SET shares=shares+1 WHERE bvid=?", (bvid,))
        elif action == "follow":
            new_state = 0 if v["is_followed"] else 1
            conn.execute("UPDATE videos SET is_followed=? WHERE owner_mid=?", (new_state, v["owner_mid"]))
        else:
            return jsonify({"ok": False, "error": f"unknown action: {action}"}), 400

        conn.commit()
        updated = dict(conn.execute("SELECT * FROM videos WHERE bvid=?", (bvid,)).fetchone())
        updated_user = dict(conn.execute("SELECT * FROM user_profile WHERE id=1").fetchone())
        return jsonify({"ok": True, "action": action, "video": updated, "coins_left": updated_user["coins"]})
    finally:
        conn.close()


@app.post("/api/video/<bvid>/danmaku")
def post_danmaku(bvid: str):
    payload = request.get_json(silent=True) or {}
    text = str(payload.get("text") or "").strip()[:100]
    time_sec = max(0, int(payload.get("time_sec") or 0))
    color = str(payload.get("color") or "#ffffff").strip()
    if color not in {"#ffffff", "#fb7299", "#00aeec", "#ffd04b", "#52c41a"}:
        color = "#ffffff"
    if not text:
        return jsonify({"ok": False, "error": "弹幕内容不能为空"}), 400
    conn = get_conn()
    try:
        if not conn.execute("SELECT 1 FROM videos WHERE bvid=?", (bvid,)).fetchone():
            return jsonify({"ok": False, "error": "video not found"}), 404
        now = int(time.time())
        cur = conn.execute(
            "INSERT INTO danmaku(bvid, time_sec, text, color, author, created_at) VALUES (?,?,?,?,?,?)",
            (bvid, time_sec, text, color, "测试用户", now),
        )
        conn.execute("UPDATE videos SET danmaku_count=danmaku_count+1 WHERE bvid=?", (bvid,))
        conn.commit()
        total = conn.execute("SELECT danmaku_count FROM videos WHERE bvid=?", (bvid,)).fetchone()[0]
        return jsonify({
            "ok": True,
            "danmaku": {
                "id": cur.lastrowid, "bvid": bvid, "time_sec": time_sec,
                "text": text, "color": color, "author": "测试用户", "created_at": now,
            },
            "danmaku_count": total,
        })
    finally:
        conn.close()


@app.post("/api/video/<bvid>/comments")
def post_comment(bvid: str):
    payload = request.get_json(silent=True) or {}
    content = str(payload.get("content") or "").strip()[:500]
    if not content:
        return jsonify({"ok": False, "error": "评论内容不能为空"}), 400
    conn = get_conn()
    try:
        if not conn.execute("SELECT 1 FROM videos WHERE bvid=?", (bvid,)).fetchone():
            return jsonify({"ok": False, "error": "video not found"}), 404
        now = int(time.time())
        cur = conn.execute(
            "INSERT INTO comments(bvid, author, content, likes, is_liked, created_at) VALUES (?,?,?,?,0,?)",
            (bvid, "测试用户", content, 0, now),
        )
        conn.commit()
        return jsonify({
            "ok": True,
            "comment": {
                "id": cur.lastrowid, "bvid": bvid, "author": "测试用户",
                "content": content, "likes": 0, "is_liked": 0,
                "created_at": now, "created_str": fmt_date(now),
            },
        })
    finally:
        conn.close()


@app.post("/api/comments/<int:comment_id>/like")
def like_comment(comment_id: int):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM comments WHERE id=?", (comment_id,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "comment not found"}), 404
        new_state = 0 if row["is_liked"] else 1
        delta = 1 if new_state else -1
        conn.execute("UPDATE comments SET is_liked=?, likes=MAX(0, likes+?) WHERE id=?", (new_state, delta, comment_id))
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM comments WHERE id=?", (comment_id,)).fetchone())
        return jsonify({"ok": True, "comment": updated})
    finally:
        conn.close()


@app.post("/api/video/<bvid>/progress")
def save_progress(bvid: str):
    payload = request.get_json(silent=True) or {}
    sec = max(0, int(payload.get("time_sec") or 0))
    conn = get_conn()
    try:
        now = int(time.time())
        conn.execute(
            """INSERT INTO watch_history(bvid, last_sec, watched_at) VALUES (?,?,?)
               ON CONFLICT(bvid) DO UPDATE SET last_sec=excluded.last_sec, watched_at=excluded.watched_at""",
            (bvid, sec, now),
        )
        conn.commit()
        return jsonify({"ok": True, "bvid": bvid, "last_sec": sec})
    finally:
        conn.close()


@app.route("/_reset", methods=["GET", "POST"])
@app.route("/api/reset", methods=["GET", "POST"])
def reset():
    return jsonify(reset_runtime_db())


@app.route("/_health")
def health():
    ensure_runtime_db()
    conn = get_conn()
    try:
        v_count = conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
        f_count = conn.execute("SELECT COUNT(*) FROM video_frames").fetchone()[0]
        return jsonify({"ok": True, "site_id": SITE_ID, "videos": v_count, "keyframes": f_count})
    finally:
        conn.close()


@app.route("/favicon.ico")
def favicon():
    return ("", 204)


ensure_runtime_db()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
