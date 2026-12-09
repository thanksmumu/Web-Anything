"""Triple-Surface Live Synced Workbench (/triple) + Shared Sync & Offline-Cache APIs."""

from __future__ import annotations

import time
from typing import Any

from flask import Blueprint, jsonify, render_template, request

from db import DEFAULT_ACTIVE_UID, get_conn, record_sync_event

triple_bp = Blueprint("triple", __name__)


def _resolve_user(conn: Any) -> dict[str, Any] | None:
    if request.cookies.get("bili_logged_out") == "1":
        return None
    token = request.cookies.get("bili_session", "").strip()
    if token:
        row = conn.execute(
            "SELECT u.* FROM sessions s JOIN users u ON u.uid = s.uid WHERE s.token = ?",
            (token,),
        ).fetchone()
        if row:
            return dict(row)
    row = conn.execute("SELECT * FROM users WHERE uid = ?", (DEFAULT_ACTIVE_UID,)).fetchone()
    return dict(row) if row else None


@triple_bp.route("/triple")
@triple_bp.route("/multi")
def triple_workbench():
    conn = get_conn()
    try:
        user = _resolve_user(conn)
        first_v = conn.execute("SELECT bvid, title FROM videos ORDER BY views DESC LIMIT 1").fetchone()
        sample_bvid = first_v["bvid"] if first_v else ""
        sample_title = first_v["title"] if first_v else ""
        return render_template(
            "triple_workbench.html",
            wb_user=user,
            sample_bvid=sample_bvid,
            sample_title=sample_title,
        )
    finally:
        conn.close()


@triple_bp.route("/api/offline-cache/<bvid>", methods=["POST"])
def api_toggle_offline_cache(bvid: str):
    data = request.get_json(silent=True) or {}
    surface = str(data.get("surface") or request.headers.get("X-Bili-Surface") or "desktop")
    quality = str(data.get("quality") or "1080P 高清").strip()[:24]
    conn = get_conn()
    try:
        user = _resolve_user(conn)
        if not user:
            return jsonify({"ok": False, "auth_required": True, "error": "请先登录"}), 401
        v_row = conn.execute("SELECT bvid, title, duration FROM videos WHERE bvid = ?", (bvid,)).fetchone()
        if not v_row:
            return jsonify({"ok": False, "error": "视频不存在"}), 404
        uid = user["uid"]
        exists = conn.execute(
            "SELECT 1 FROM offline_caches WHERE uid = ? AND bvid = ?", (uid, bvid)
        ).fetchone()
        size_mb = max(28, min(420, int(v_row["duration"] or 180) // 3))
        if exists:
            conn.execute("DELETE FROM offline_caches WHERE uid = ? AND bvid = ?", (uid, bvid))
            is_cached = False
            record_sync_event(conn, surface, "offline_cache_remove", f"移除缓存《{v_row['title'][:16]}》", bvid=bvid, uid=uid)
        else:
            conn.execute(
                """INSERT INTO offline_caches(uid, bvid, quality, size_mb, surface, cached_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (uid, bvid, quality, size_mb, surface, int(time.time())),
            )
            is_cached = True
            record_sync_event(conn, surface, "offline_cache_add", f"离线缓存《{v_row['title'][:16]}》", bvid=bvid, uid=uid)
        conn.commit()
        cache_count = int(conn.execute("SELECT COUNT(*) FROM offline_caches WHERE uid = ?", (uid,)).fetchone()[0])
        return jsonify({"ok": True, "bvid": bvid, "is_cached": is_cached, "size_mb": size_mb, "cache_count": cache_count})
    finally:
        conn.close()


@triple_bp.route("/api/sync/state")
def api_sync_state():
    conn = get_conn()
    try:
        user = _resolve_user(conn)
        uid = user["uid"] if user else None
        totals = {
            "videos": int(conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0]),
            "danmaku": int(conn.execute("SELECT COUNT(*) FROM danmaku").fetchone()[0]),
            "comments": int(conn.execute("SELECT COUNT(*) FROM comments").fetchone()[0]),
            "dynamics": int(conn.execute("SELECT COUNT(*) FROM dynamics").fetchone()[0]),
        }
        user_state = None
        if user and uid is not None:
            user_state = {
                "uid": uid,
                "uname": user["uname"],
                "level": user["level"],
                "coins": user["coins"],
                "likes": int(conn.execute("SELECT COUNT(*) FROM user_video_actions WHERE uid = ? AND is_liked = 1", (uid,)).fetchone()[0]),
                "favorites": int(conn.execute("SELECT COUNT(DISTINCT bvid) FROM favorite_items WHERE uid = ?", (uid,)).fetchone()[0]),
                "following": int(conn.execute("SELECT COUNT(*) FROM follows WHERE follower_uid = ?", (uid,)).fetchone()[0]),
                "history": int(conn.execute("SELECT COUNT(*) FROM watch_history WHERE uid = ?", (uid,)).fetchone()[0]),
                "caches": int(conn.execute("SELECT COUNT(*) FROM offline_caches WHERE uid = ?", (uid,)).fetchone()[0]),
            }
        events = [
            dict(r)
            for r in conn.execute("SELECT id, surface, action, detail, bvid, created_at FROM sync_events ORDER BY id DESC LIMIT 12").fetchall()
        ]
        rev = events[0]["id"] if events else 0
        return jsonify({"ok": True, "rev": rev, "totals": totals, "user": user_state, "events": events})
    finally:
        conn.close()
