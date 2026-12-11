"""Multi-user SQLite database layer with deterministic byte-identical reset for Bilibili."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import time
from typing import Any

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parent
SEED_DIR = ROOT / "instance_seed"
RUNTIME_DIR = ROOT / "instance"
SEED_DB = SEED_DIR / "seed.db"
RUNTIME_DB = RUNTIME_DIR / "app.db"
MANIFEST_PATH = ROOT / "seed_manifest.json"

DEFAULT_ACTIVE_UID = 354672109
ALT_USER_UID = 354672110

SCHEMA_SQL = """
PRAGMA foreign_keys = OFF;

CREATE TABLE IF NOT EXISTS users (
    uid INTEGER PRIMARY KEY,
    username TEXT UNIQUE,
    phone TEXT UNIQUE,
    password_hash TEXT NOT NULL DEFAULT '',
    uname TEXT NOT NULL,
    avatar TEXT NOT NULL,
    level INTEGER NOT NULL DEFAULT 5,
    coins INTEGER NOT NULL DEFAULT 50,
    b_coins INTEGER NOT NULL DEFAULT 6,
    is_vip INTEGER NOT NULL DEFAULT 0,
    vip_label TEXT NOT NULL DEFAULT '',
    bio TEXT NOT NULL DEFAULT '',
    follower_count INTEGER NOT NULL DEFAULT 0,
    is_creator INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    uid INTEGER NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS videos (
    bvid TEXT PRIMARY KEY,
    aid INTEGER NOT NULL DEFAULT 0,
    cid INTEGER NOT NULL DEFAULT 0,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    channel TEXT NOT NULL,
    tname TEXT NOT NULL DEFAULT '',
    duration INTEGER NOT NULL DEFAULT 180,
    pubdate INTEGER NOT NULL,
    cover TEXT NOT NULL,
    owner_mid INTEGER NOT NULL,
    owner_name TEXT NOT NULL,
    owner_avatar TEXT NOT NULL,
    views INTEGER NOT NULL DEFAULT 0,
    danmaku_count INTEGER NOT NULL DEFAULT 0,
    likes INTEGER NOT NULL DEFAULT 0,
    coins INTEGER NOT NULL DEFAULT 0,
    favorites INTEGER NOT NULL DEFAULT 0,
    shares INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS video_frames (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bvid TEXT NOT NULL,
    seq INTEGER NOT NULL,
    time_sec INTEGER NOT NULL,
    src TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_video_frames_bvid ON video_frames(bvid, seq);

CREATE TABLE IF NOT EXISTS danmaku (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bvid TEXT NOT NULL,
    time_sec INTEGER NOT NULL DEFAULT 0,
    text TEXT NOT NULL,
    color TEXT NOT NULL DEFAULT '#ffffff',
    mode TEXT NOT NULL DEFAULT 'scroll',
    author_uid INTEGER NOT NULL DEFAULT 0,
    author TEXT NOT NULL DEFAULT '用户',
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_danmaku_bvid ON danmaku(bvid, time_sec);

CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bvid TEXT NOT NULL,
    parent_id INTEGER DEFAULT NULL,
    author_uid INTEGER NOT NULL DEFAULT 0,
    author TEXT NOT NULL,
    author_avatar TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL,
    likes INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_comments_bvid ON comments(bvid, created_at DESC);

CREATE TABLE IF NOT EXISTS comment_likes (
    uid INTEGER NOT NULL,
    comment_id INTEGER NOT NULL,
    PRIMARY KEY (uid, comment_id)
);

CREATE TABLE IF NOT EXISTS user_video_actions (
    uid INTEGER NOT NULL,
    bvid TEXT NOT NULL,
    is_liked INTEGER NOT NULL DEFAULT 0,
    coin_count INTEGER NOT NULL DEFAULT 0,
    is_favorited INTEGER NOT NULL DEFAULT 0,
    is_watch_later INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (uid, bvid)
);

CREATE TABLE IF NOT EXISTS favorite_folders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid INTEGER NOT NULL,
    name TEXT NOT NULL,
    is_default INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS favorite_items (
    folder_id INTEGER NOT NULL,
    uid INTEGER NOT NULL,
    bvid TEXT NOT NULL,
    added_at INTEGER NOT NULL,
    PRIMARY KEY (folder_id, bvid)
);

CREATE TABLE IF NOT EXISTS follows (
    follower_uid INTEGER NOT NULL,
    target_uid INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (follower_uid, target_uid)
);

CREATE TABLE IF NOT EXISTS watch_history (
    uid INTEGER NOT NULL,
    bvid TEXT NOT NULL,
    last_sec INTEGER NOT NULL DEFAULT 0,
    watched_at INTEGER NOT NULL,
    PRIMARY KEY (uid, bvid)
);

CREATE TABLE IF NOT EXISTS dynamics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid INTEGER NOT NULL,
    content TEXT NOT NULL,
    bvid TEXT DEFAULT NULL,
    likes INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS dynamic_likes (
    uid INTEGER NOT NULL,
    dynamic_id INTEGER NOT NULL,
    PRIMARY KEY (uid, dynamic_id)
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sender_uid INTEGER NOT NULL,
    receiver_uid INTEGER NOT NULL,
    category TEXT NOT NULL DEFAULT 'chat',
    content TEXT NOT NULL,
    related_bvid TEXT DEFAULT NULL,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS hot_searches (
    rank INTEGER PRIMARY KEY,
    keyword TEXT NOT NULL,
    badge TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS search_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid INTEGER NOT NULL,
    keyword TEXT NOT NULL,
    searched_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS offline_caches (
    uid INTEGER NOT NULL,
    bvid TEXT NOT NULL,
    quality TEXT NOT NULL DEFAULT '1080P 高清',
    size_mb INTEGER NOT NULL DEFAULT 64,
    surface TEXT NOT NULL DEFAULT 'desktop',
    cached_at INTEGER NOT NULL,
    PRIMARY KEY (uid, bvid)
);

CREATE TABLE IF NOT EXISTS sync_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    surface TEXT NOT NULL DEFAULT 'web',
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    bvid TEXT DEFAULT NULL,
    uid INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS wallet_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid INTEGER NOT NULL,
    kind TEXT NOT NULL DEFAULT 'recharge',
    amount INTEGER NOT NULL DEFAULT 0,
    title TEXT NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS live_danmaku (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id TEXT NOT NULL,
    uid INTEGER NOT NULL DEFAULT 0,
    author TEXT NOT NULL,
    content TEXT NOT NULL,
    gift_name TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_live_danmaku_room ON live_danmaku(room_id, id DESC);

CREATE TABLE IF NOT EXISTS judgement_votes (
    case_id TEXT NOT NULL,
    uid INTEGER NOT NULL,
    verdict TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (case_id, uid)
);
CREATE TABLE IF NOT EXISTS charity_donations (
 id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, project_id TEXT NOT NULL, coins INTEGER NOT NULL DEFAULT 1, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS live_host_rooms (
 uid INTEGER PRIMARY KEY, room_id TEXT UNIQUE NOT NULL, title TEXT NOT NULL, area TEXT NOT NULL DEFAULT '娱乐'
);
CREATE TABLE IF NOT EXISTS opus_posts (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, author TEXT NOT NULL, avatar TEXT NOT NULL,
 date TEXT NOT NULL, cover TEXT NOT NULL, bvid TEXT NOT NULL, paragraphs TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS opus_likes (
 opus_id TEXT NOT NULL REFERENCES opus_posts(id), uid INTEGER NOT NULL, PRIMARY KEY(opus_id,uid)
);
CREATE TABLE IF NOT EXISTS opus_comments (
 id INTEGER PRIMARY KEY, opus_id TEXT NOT NULL REFERENCES opus_posts(id), uid INTEGER NOT NULL,
 content TEXT NOT NULL, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS manga_shelf (
 uid INTEGER NOT NULL, mc_id TEXT NOT NULL, chapter INTEGER NOT NULL DEFAULT 1,
 updated_at INTEGER NOT NULL, PRIMARY KEY(uid,mc_id)
);
CREATE TABLE IF NOT EXISTS account_quiz (
 uid INTEGER PRIMARY KEY, score INTEGER NOT NULL, completed_at INTEGER NOT NULL
);

"""


def hash_password(raw: str) -> str:
    return hashlib.sha256(f"bili-local-salt-v1:{raw}".encode("utf-8")).hexdigest()


def verify_password(raw: str, stored_hash: str) -> bool:
    return bool(stored_hash) and secrets.compare_digest(hash_password(raw), stored_hash)


def _ensure_user_avatars() -> None:
    avatars_dir = ROOT / "static" / "avatars"
    avatars_dir.mkdir(parents=True, exist_ok=True)
    specs = [
        ("user_default.jpg", (0, 174, 236), (255, 255, 255)),
        ("user_alt.jpg", (251, 114, 153), (255, 255, 255)),
    ]
    for fname, bg, fg in specs:
        p = avatars_dir / fname
        if p.is_file():
            continue
        im = Image.new("RGB", (128, 128), bg)
        draw = ImageDraw.Draw(im)
        # Clean stylized Bilibili TV silhouette avatar
        draw.rounded_rectangle([24, 38, 104, 96], radius=14, outline=fg, width=5)
        draw.line([44, 24, 56, 38], fill=fg, width=5)
        draw.line([84, 24, 72, 38], fill=fg, width=5)
        draw.ellipse([44, 58, 54, 68], fill=fg)
        draw.ellipse([74, 58, 84, 68], fill=fg)
        draw.arc([52, 68, 76, 84], start=15, end=165, fill=fg, width=4)
        im.save(p, "JPEG", quality=90)


def build_seed_db(force: bool = False) -> Path:
    SEED_DIR.mkdir(parents=True, exist_ok=True)
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    if SEED_DB.is_file() and not force:
        return SEED_DB

    _ensure_user_avatars()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    videos = manifest.get("videos", [])
    captured_avatars = manifest.get("captured_up_avatars", [])
    for v in videos:
        if captured_avatars and not v.get("owner_avatar", "").startswith("/static/avatars/up_"):
            v["owner_avatar"] = captured_avatars[int(v["owner_mid"]) % len(captured_avatars)]
    hot_searches = manifest.get("hot_searches", [])
    now = int(manifest.get("captured_at") or time.time())

    tmp_db = SEED_DIR / ".seed.db.tmp"
    if tmp_db.exists():
        tmp_db.unlink()

    conn = sqlite3.connect(tmp_db)
    conn.executescript(SCHEMA_SQL)

    # 1. Seed two realistic local logged-in accounts (primary default + alternate for multi-user/auth testing)
    seed_users = [
        (
            DEFAULT_ACTIVE_UID,
            "qingkong",
            "13800138001",
            hash_password("bili2026"),
            "青空旅人",
            "/static/avatars/user_default.jpg",
            5,
            50,
            6,
            1,
            "年度大会员",
            "记录日常与喜欢的好视频，欢迎交流～",
            128,
            0,
        ),
        (
            ALT_USER_UID,
            "xinghai",
            "13800138002",
            hash_password("bili2026"),
            "星海观测者",
            "/static/avatars/user_alt.jpg",
            4,
            32,
            0,
            0,
            "",
            "科技、游戏与动画爱好者",
            45,
            0,
        ),
    ]
    conn.executemany(
        """INSERT INTO users(
            uid, username, phone, password_hash, uname, avatar, level, coins, b_coins,
            is_vip, vip_label, bio, follower_count, is_creator
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        seed_users,
    )

    conn.execute("INSERT INTO live_host_rooms VALUES (?, ?, ?, ?)", (DEFAULT_ACTIVE_UID, "local354672109", "青空旅人的直播间", "娱乐"))
    for idx, v in enumerate(videos[:5]):
        conn.execute("INSERT INTO opus_posts VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (str(1131342502318571528 + idx), v["title"], v["owner_name"], v["owner_avatar"], "2026-12-09",
             v["cover"], v["bvid"], json.dumps([v.get("desc") or v["title"], "欢迎在评论区交流观看感受。"], ensure_ascii=False)))

    # 2. Seed all video UP主 accounts into users table so /space/<uid> works for every creator
    seen_creators: set[int] = {DEFAULT_ACTIVE_UID, ALT_USER_UID}
    for v in videos:
        mid = int(v["owner_mid"])
        if mid in seen_creators:
            continue
        seen_creators.add(mid)
        conn.execute(
            """INSERT INTO users(
                uid, username, phone, password_hash, uname, avatar, level, coins, b_coins,
                is_vip, vip_label, bio, follower_count, is_creator
            ) VALUES (?, NULL, NULL, '', ?, ?, 6, 999, 0, 1, '知名UP主', ?, ?, 1)""",
            (
                mid,
                v["owner_name"],
                v["owner_avatar"],
                f"{v['channel']}区创作者 · 感谢每一位三连支持的小伙伴！",
                max(12000, int(v.get("views", 100000) // 4)),
            ),
        )

    # 3. Seed videos, 5-10s keyframes, danmaku, and comments
    for v in videos:
        conn.execute(
            """INSERT INTO videos(
                bvid, aid, cid, title, description, channel, tname, duration, pubdate,
                cover, owner_mid, owner_name, owner_avatar, views, danmaku_count,
                likes, coins, favorites, shares
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                v["bvid"],
                int(v.get("aid", 0)),
                int(v.get("cid", 0)),
                v["title"],
                v.get("desc", ""),
                v["channel"],
                v.get("tname", v["channel"]),
                int(v.get("duration", 180)),
                int(v.get("pubdate", now - 86400)),
                v["cover"],
                int(v["owner_mid"]),
                v["owner_name"],
                v["owner_avatar"],
                int(v.get("views", 100000)),
                int(v.get("danmaku", 500)),
                int(v.get("likes", 5000)),
                int(v.get("coins", 1000)),
                int(v.get("favorites", 1500)),
                int(v.get("shares", 300)),
            ),
        )
        for fr in v.get("frames", []):
            conn.execute(
                "INSERT INTO video_frames(bvid, seq, time_sec, src) VALUES (?, ?, ?, ?)",
                (v["bvid"], int(fr["seq"]), int(fr["time_sec"]), fr["src"]),
            )
        for dm in v.get("danmaku_rows", []):
            conn.execute(
                """INSERT INTO danmaku(bvid, time_sec, text, color, mode, author_uid, author, created_at)
                   VALUES (?, ?, ?, ?, 'scroll', 0, '路人观众', ?)""",
                (v["bvid"], int(dm["time_sec"]), dm["text"], dm.get("color", "#ffffff"), now - 7200),
            )
        for cm in v.get("comment_rows", []):
            conn.execute(
                """INSERT INTO comments(bvid, parent_id, author_uid, author, author_avatar, content, likes, created_at)
                   VALUES (?, NULL, ?, ?, '/static/avatars/user_alt.jpg', ?, ?, ?)""",
                (
                    v["bvid"],
                    int(cm.get("author_uid", 0)),
                    cm["author"],
                    cm["content"],
                    int(cm.get("likes", 0)),
                    int(cm.get("created_at", now - 3600)),
                ),
            )

    # 4. Seed default favorite folders for both accounts
    cur = conn.execute(
        "INSERT INTO favorite_folders(uid, name, is_default, created_at) VALUES (?, '默认收藏夹', 1, ?)",
        (DEFAULT_ACTIVE_UID, now - 86400 * 30),
    )
    default_folder_id = cur.lastrowid
    conn.execute(
        "INSERT INTO favorite_folders(uid, name, is_default, created_at) VALUES (?, '精选学习', 0, ?)",
        (DEFAULT_ACTIVE_UID, now - 86400 * 15),
    )
    conn.execute(
        "INSERT INTO favorite_folders(uid, name, is_default, created_at) VALUES (?, '默认收藏夹', 1, ?)",
        (ALT_USER_UID, now - 86400 * 20),
    )

    # 5. Seed realistic initial activity for default logged-in user (follows, favorites, watch history, dynamics, messages)
    if len(videos) >= 6:
        # Follow first 4 creators
        followed_mids: list[int] = []
        for v in videos[:6]:
            mid = int(v["owner_mid"])
            if mid not in followed_mids and len(followed_mids) < 4:
                followed_mids.append(mid)
                conn.execute(
                    "INSERT OR IGNORE INTO follows(follower_uid, target_uid, created_at) VALUES (?, ?, ?)",
                    (DEFAULT_ACTIVE_UID, mid, now - 86400 * 5),
                )
        # Seed 2 initial favorites + 1 watch later + 3 watch history items
        for i, v in enumerate(videos[:2]):
            conn.execute(
                "INSERT OR IGNORE INTO favorite_items(folder_id, uid, bvid, added_at) VALUES (?, ?, ?, ?)",
                (default_folder_id, DEFAULT_ACTIVE_UID, v["bvid"], now - 3600 * (i + 2)),
            )
            conn.execute(
                """INSERT INTO user_video_actions(uid, bvid, is_liked, coin_count, is_favorited, is_watch_later, updated_at)
                   VALUES (?, ?, 1, 0, 1, 0, ?)""",
                (DEFAULT_ACTIVE_UID, v["bvid"], now - 3600 * (i + 2)),
            )
        conn.execute(
            """INSERT INTO user_video_actions(uid, bvid, is_liked, coin_count, is_favorited, is_watch_later, updated_at)
               VALUES (?, ?, 0, 0, 0, 1, ?)""",
            (DEFAULT_ACTIVE_UID, videos[2]["bvid"], now - 5400),
        )
        for i, v in enumerate(videos[:3]):
            conn.execute(
                "INSERT OR IGNORE INTO watch_history(uid, bvid, last_sec, watched_at) VALUES (?, ?, ?, ?)",
                (DEFAULT_ACTIVE_UID, v["bvid"], min(45, max(10, int(v["duration"]) // 4)), now - 1800 * (i + 1)),
            )
        # Seed UP主 & user dynamics
        for i, v in enumerate(videos[:5]):
            conn.execute(
                "INSERT INTO dynamics(uid, content, bvid, likes, created_at) VALUES (?, ?, ?, ?, ?)",
                (
                    int(v["owner_mid"]),
                    f"新视频上线啦！{v['title']}，欢迎大家在评论区聊聊看法～",
                    v["bvid"],
                    max(42, int(v.get("likes", 500)) // 12),
                    now - 3600 * (i + 1),
                ),
            )
        conn.execute(
            "INSERT INTO dynamics(uid, content, bvid, likes, created_at) VALUES (?, ?, NULL, 12, ?)",
            (DEFAULT_ACTIVE_UID, "今天刷到了好几个宝藏视频，收藏夹又要满啦！", now - 7200),
        )
        # Seed realistic notifications & private chat messages
        seed_msgs = [
            (
                int(videos[0]["owner_mid"]),
                DEFAULT_ACTIVE_UID,
                "reply",
                f"回复了你的评论：「感谢支持！下期已经在剪辑中啦～」",
                videos[0]["bvid"],
                0,
                now - 1200,
            ),
            (
                ALT_USER_UID,
                DEFAULT_ACTIVE_UID,
                "like",
                "赞了你在视频下的评论",
                videos[1]["bvid"],
                0,
                now - 3400,
            ),
            (
                ALT_USER_UID,
                DEFAULT_ACTIVE_UID,
                "chat",
                "嗨！你昨天分享的那个视频太有意思了，后面还有推荐吗？",
                videos[0]["bvid"],
                0,
                now - 5200,
            ),
            (
                int(videos[1]["owner_mid"]),
                DEFAULT_ACTIVE_UID,
                "system",
                "你关注的 UP 主发布了新投稿，快去看看吧！",
                videos[1]["bvid"],
                1,
                now - 18000,
            ),
        ]
        conn.executemany(
            """INSERT INTO messages(sender_uid, receiver_uid, category, content, related_bvid, is_read, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            seed_msgs,
        )

    # 6. Seed hot searches & initial search history
    badges = ["热", "新", "热", "", "新", "", "", "", "", ""]
    for idx, kw in enumerate(hot_searches[:10], 1):
        conn.execute(
            "INSERT INTO hot_searches(rank, keyword, badge) VALUES (?, ?, ?)",
            (idx, kw, badges[idx - 1] if idx - 1 < len(badges) else ""),
        )
    for idx, kw in enumerate(hot_searches[:3]):
        conn.execute(
            "INSERT INTO search_history(uid, keyword, searched_at) VALUES (?, ?, ?)",
            (DEFAULT_ACTIVE_UID, kw, now - 3600 * (idx + 1)),
        )

    # 7. Seed 2 initial offline cached videos for Desktop/Mobile cache shelves
    if len(videos) >= 4:
        for idx, v in enumerate(videos[:2]):
            size_mb = max(28, min(420, int(v.get("duration", 180)) // 3))
            conn.execute(
                """INSERT OR IGNORE INTO offline_caches(uid, bvid, quality, size_mb, surface, cached_at)
                   VALUES (?, ?, '1080P 高清', ?, 'desktop', ?)""",
                (DEFAULT_ACTIVE_UID, v["bvid"], size_mb, now - 7200 * (idx + 1)),
            )

    # Seed wallet transactions & sample live danmaku deterministically
    for idx, (kind, amount, title) in enumerate([
        ("recharge", 6, "大会员月度赠送 B币券"),
        ("recharge", 15, "B币余额充值（支付宝）"),
        ("spend", -15, "开通年度大会员优惠抵扣"),
    ]):
        conn.execute(
            "INSERT INTO wallet_transactions(uid, kind, amount, title, created_at) VALUES (?, ?, ?, ?, ?)",
            (DEFAULT_ACTIVE_UID, kind, amount, title, now - 86400 * (idx + 1)),
        )

    for idx, (author, text, gift) in enumerate([
        ("星辰观众", "主播晚上好，今天这把稳了！", ""),
        ("深夜弹幕君", "666666 画质超清晰", ""),
        ("可乐加冰", "投喂了一个 小电视飞船 ×1", "小电视飞船"),
    ]):
        conn.execute(
            "INSERT INTO live_danmaku(room_id, uid, author, content, gift_name, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("default", ALT_USER_UID, author, text, gift, now - 180 * (idx + 1)),
        )

    conn.commit()
    conn.close()
    os.replace(tmp_db, SEED_DB)
    shutil.copy2(SEED_DB, RUNTIME_DB)
    return SEED_DB


def ensure_runtime_db() -> Path:
    if not SEED_DB.is_file():
        build_seed_db(force=True)
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    if not RUNTIME_DB.is_file():
        shutil.copy2(SEED_DB, RUNTIME_DB)
    return RUNTIME_DB


def reset_runtime_db() -> str:
    ensure_runtime_db()
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    for suffix in ("-wal", "-shm"):
        extra = Path(str(RUNTIME_DB) + suffix)
        if extra.exists():
            extra.unlink()
    tmp = RUNTIME_DIR / f".app.db.reset.{os.getpid()}"
    shutil.copy2(SEED_DB, tmp)
    os.replace(tmp, RUNTIME_DB)
    return hashlib.sha256(RUNTIME_DB.read_bytes()).hexdigest()


def get_conn() -> sqlite3.Connection:
    ensure_runtime_db()
    conn = sqlite3.connect(RUNTIME_DB, timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def record_sync_event(
    conn: sqlite3.Connection,
    surface: str,
    action: str,
    detail: str,
    *,
    bvid: str | None = None,
    uid: int = 0,
) -> int:
    """Append a cross-surface sync audit event inside an active SQLite transaction."""
    surf = (surface or "web").strip().lower()
    if surf not in ("web", "desktop", "mobile", "system"):
        surf = "web"
    cur = conn.execute(
        """INSERT INTO sync_events(surface, action, detail, bvid, uid, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (surf, action, detail[:160], bvid, int(uid or 0), int(time.time())),
    )
    return int(cur.lastrowid or 0)


if __name__ == "__main__":
    p = build_seed_db(force=True)
    print("Built seed DB:", p, "sha256:", hashlib.sha256(p.read_bytes()).hexdigest()[:16])
